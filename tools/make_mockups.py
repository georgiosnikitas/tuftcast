#!/usr/bin/env python3
"""Renders every tuftcast screen to a PNG in mockups/.

It runs the real app code (tuftcast/__init__.py, tc_pages.py, tc_art.py) against
a stand-in for the badge's drawing API that paints with Pillow, and feeds it a
made-up forecast, so the pictures always match the code.

    pip install pillow numpy
    python3 tools/make_mockups.py --font /path/to/MonaSans-Medium.ttf

The badge uses Mona Sans Medium (free from https://github.com/github/mona-sans).
Without --font a system sans-serif is used and the text widths will differ.

This is an approximation of the badge renderer: shapes, gradients and text are
close, but the vignette and the font rasteriser are not identical to the device.
"""

import argparse
import builtins
import datetime
import importlib.util
import math
import os
import sys
import types

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "tuftcast")

W = 320
H = 240
SCALE = 2  # output pixels per badge pixel
SUPERSAMPLE = 4  # shape masks are drawn this much larger, then averaged down

FALLBACK_FONTS = (
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/SFNS.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
)
LINE = 1.2  # measure_text() height, as a multiple of the text size
CAP = 0.7  # cap height of the font, as a multiple of the text size

LINEAR, RADIAL = 1, 2
ALIGN_INNER, ALIGN_CENTER, ALIGN_OUTER = 1, 2, 3
PATH_OPEN, CAP_ROUND, JOIN_ROUND = 16, 32, 64


# ------------------------------------------------------------ firmware stand-ins

class Vec2:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class Gradient:
    def __init__(self, kind, x1, y1, x2, y2, stops):
        self.kind = kind
        self.x1, self.y1, self.x2, self.y2 = x1, y1, x2, y2
        self.pos = [s[0] for s in stops]
        self.chan = [[s[1][c] for s in stops] for c in range(4)]

    def sample(self, x0, y0, x1, y1):
        """RGBA (floats) for the canvas pixels x0..x1, y0..y1."""
        gx, gy = np.meshgrid((np.arange(x0, x1) + 0.5) / SCALE, (np.arange(y0, y1) + 0.5) / SCALE)
        if self.kind == LINEAR:
            dx, dy = self.x2 - self.x1, self.y2 - self.y1
            t = ((gx - self.x1) * dx + (gy - self.y1) * dy) / (dx * dx + dy * dy)
        else:
            t = np.hypot(gx - self.x1, gy - self.y1) / math.hypot(self.x2 - self.x1, self.y2 - self.y1)
        t = np.clip(t, 0, 1)
        return np.stack([np.interp(t, self.pos, c) for c in self.chan], axis=-1).astype(np.float32)


class Shape:
    """A recorded shape. Its mask is drawn when a Surface fills it."""

    def __init__(self, kind, *args, hole=None):
        self.kind = kind
        self.args = args
        self.hole = hole
        self.width = None
        self.flags = 0

    def stroke(self, width, flags=0):
        s = Shape(self.kind, *self.args, hole=self.hole)
        s.width, s.flags = width, flags
        return s

    def bounds(self):
        k, a = self.kind, self.args
        if k in ("rect", "rrect"):
            b = (a[0], a[1], a[0] + a[2], a[1] + a[3])
        elif k == "circle":
            b = (a[0] - a[2], a[1] - a[2], a[0] + a[2], a[1] + a[2])
        elif k == "arc":
            b = (a[0] - a[3], a[1] - a[3], a[0] + a[3], a[1] + a[3])
        elif k == "line":
            pad = a[4]
            b = (min(a[0], a[2]) - pad, min(a[1], a[3]) - pad, max(a[0], a[2]) + pad, max(a[1], a[3]) + pad)
        else:
            xs = [p.x for p in a[0]]
            ys = [p.y for p in a[0]]
            b = (min(xs), min(ys), max(xs), max(ys))
        pad = (self.width or 0) + 1
        return b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad

    def inset(self, d):
        a = self.args
        if self.kind == "rect":
            return Shape("rect", a[0] + d, a[1] + d, a[2] - 2 * d, a[3] - 2 * d)
        if self.kind == "rrect":
            return Shape("rrect", a[0] + d, a[1] + d, a[2] - 2 * d, a[3] - 2 * d, max(a[4] - d, 0))
        if self.kind == "circle":
            return Shape("circle", a[0], a[1], a[2] - d)
        raise ValueError("cannot outline a " + self.kind)

    def draw(self, d, tf, k):
        if self.width is None:
            self._fill(d, tf, k, 255)
        elif self.kind == "custom":
            pts = [tf(p.x, p.y) for p in self.args[0]]
            if not self.flags & PATH_OPEN:
                pts.append(pts[0])
            w = max(1, round(self.width * k))
            d.line(pts, fill=255, width=w, joint="curve")
            if self.flags & CAP_ROUND:
                for x, y in (pts[0], pts[-1]):
                    d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)
        else:
            w, align = self.width, self.flags & 3
            if align == ALIGN_INNER:
                outer, inner = Shape(self.kind, *self.args), self.inset(w)
            elif align == ALIGN_CENTER:
                outer, inner = self.inset(-w / 2), self.inset(w / 2)
            else:
                outer, inner = self.inset(-w), Shape(self.kind, *self.args)
            outer._fill(d, tf, k, 255)
            inner._fill(d, tf, k, 0)

    def _fill(self, d, tf, k, v):
        a = self.args
        if self.kind in ("rect", "rrect", "circle"):
            if self.kind == "circle":
                x, y, w, h = a[0] - a[2], a[1] - a[2], a[2] * 2, a[2] * 2
            else:
                x, y, w, h = a[:4]
            if w <= 0 or h <= 0:
                return
            (x0, y0), (x1, y1) = tf(x, y), tf(x + w, y + h)
            box = [x0, y0, x1 - 1, y1 - 1]
            if self.kind == "rect":
                d.rectangle(box, fill=v)
            elif self.kind == "rrect":
                d.rounded_rectangle(box, radius=min(a[4] * k, (x1 - x0) / 2, (y1 - y0) / 2), fill=v)
            else:
                d.ellipse(box, fill=v)
        elif self.kind == "arc":
            cx, cy, ri, ro, a0, a1 = a
            span = abs(a1 - a0) >= 360
            for r, fill in ((ro, v), (ri, 0 if v else 255)):
                if r <= 0:
                    continue
                (x0, y0), (x1, y1) = tf(cx - r, cy - r), tf(cx + r, cy + r)
                if span:
                    d.ellipse([x0, y0, x1, y1], fill=fill)
                else:  # the app's angles run clockwise from 12 o'clock, Pillow's from 3 o'clock
                    d.pieslice([x0, y0, x1, y1], a0 - 90, a1 - 90, fill=fill)
        elif self.kind == "line":
            x1, y1, x2, y2, w = a
            length = math.hypot(x2 - x1, y2 - y1) or 1
            nx, ny = -(y2 - y1) / length * w / 2, (x2 - x1) / length * w / 2
            d.polygon([tf(x1 + nx, y1 + ny), tf(x2 + nx, y2 + ny), tf(x2 - nx, y2 - ny), tf(x1 - nx, y1 - ny)], fill=v)
        else:
            d.polygon([tf(p.x, p.y) for p in a[0]], fill=v)
            if self.hole:
                d.polygon([tf(p.x, p.y) for p in self.hole], fill=0 if v else 255)


class Fonts:
    path = None
    cache = {}

    @classmethod
    def get(cls, px):
        px = round(px, 2)
        if px not in cls.cache:
            cls.cache[px] = ImageFont.truetype(cls.path, px)
        return cls.cache[px]


class Surface:
    """The screen, or an off-screen image: RGB floats at SCALE pixels per badge pixel."""

    def __init__(self, w, h):
        self.width, self.height = w, h
        self.px = np.zeros((h * SCALE, w * SCALE, 3), np.float32)
        self.mask = None  # per-pixel alpha for loaded PNGs
        self.pen = (255, 255, 255, 255)
        self.alpha = 255
        self.antialias = 0
        self.font = None

    # ---- painting

    def _paint(self, ox, oy, cov, alpha=None):
        h, w = cov.shape
        x0, y0 = max(ox, 0), max(oy, 0)
        x1, y1 = min(ox + w, self.px.shape[1]), min(oy + h, self.px.shape[0])
        if x1 <= x0 or y1 <= y0:
            return
        cov = cov[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        pen = self.pen
        if isinstance(pen, Gradient):
            rgba = pen.sample(x0, y0, x1, y1)
            a = cov * rgba[..., 3] / 255
            col = rgba[..., :3]
        else:
            a = cov * (pen[3] / 255)
            col = np.array(pen[:3], np.float32)
        a = (a * ((self.alpha if alpha is None else alpha) / 255))[..., None]
        reg = self.px[y0:y1, x0:x1]
        reg += (col - reg) * a

    def shape(self, sh):
        shapes = sh if isinstance(sh, list) else [sh]  # a list is filled as one piece, so overlaps stay solid
        bounds = [s.bounds() for s in shapes]
        x0, y0 = min(b[0] for b in bounds), min(b[1] for b in bounds)
        x1, y1 = max(b[2] for b in bounds), max(b[3] for b in bounds)
        ox, oy = max(math.floor(x0 * SCALE) - 1, 0), max(math.floor(y0 * SCALE) - 1, 0)
        ex, ey = min(math.ceil(x1 * SCALE) + 1, self.px.shape[1]), min(math.ceil(y1 * SCALE) + 1, self.px.shape[0])
        if ex <= ox or ey <= oy:
            return
        k = SCALE * SUPERSAMPLE
        img = Image.new("L", ((ex - ox) * SUPERSAMPLE, (ey - oy) * SUPERSAMPLE), 0)
        draw = ImageDraw.Draw(img)
        for s in shapes:
            s.draw(draw, lambda x, y: ((x * SCALE - ox) * SUPERSAMPLE, (y * SCALE - oy) * SUPERSAMPLE), k)
        self._paint(ox, oy, np.asarray(img.reduce(SUPERSAMPLE), np.float32) / 255)

    def rectangle(self, x, y, w, h):
        x0, y0, x1, y1 = round(x * SCALE), round(y * SCALE), round((x + w) * SCALE), round((y + h) * SCALE)
        if x1 > x0 and y1 > y0:
            self._paint(x0, y0, np.ones((y1 - y0, x1 - x0), np.float32))

    def circle(self, x, y, r):
        self.shape(Shape("circle", x, y, r))

    def line(self, x1, y1, x2, y2):
        self.shape(Shape("line", x1, y1, x2, y2, 1))

    def clear(self):
        keep, self.alpha = self.alpha, 255
        self._paint(0, 0, np.ones(self.px.shape[:2], np.float32))
        self.alpha = keep

    def vignette(self, amount):
        ys, xs = np.mgrid[0:self.px.shape[0], 0:self.px.shape[1]].astype(np.float32)
        r = np.hypot((xs / self.px.shape[1] - 0.5) * 2, (ys / self.px.shape[0] - 0.5) * 2) / math.sqrt(2)
        self.px *= (1 - amount / 100.0 * 0.6 * np.clip(r, 0, 1) ** 2)[..., None]

    def blit(self, src, x, y):
        ox, oy = round(x * SCALE), round(y * SCALE)
        h, w = src.px.shape[:2]
        x0, y0 = max(ox, 0), max(oy, 0)
        x1, y1 = min(ox + w, self.px.shape[1]), min(oy + h, self.px.shape[0])
        if x1 <= x0 or y1 <= y0:
            return
        s = src.px[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        a = np.ones(s.shape[:2], np.float32) if src.mask is None else src.mask[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
        a = (a * (self.alpha / 255))[..., None]
        reg = self.px[y0:y1, x0:x1]
        reg += (s - reg) * a

    # ---- text

    def measure_text(self, s, size):
        return Fonts.get(size * SCALE).getlength(s) / SCALE, size * LINE

    def text(self, s, x, y, size):
        """(x, y) is the top left of a text_h tall box; the cap height is centred in it."""
        f = Fonts.get(size * SCALE)
        base = (y + size * LINE / 2 + size * CAP / 2) * SCALE
        l, t, r, b = f.getbbox(s, anchor="ls")
        ox, oy = math.floor(x * SCALE + l) - 1, math.floor(base + t) - 1
        img = Image.new("L", (math.ceil(r - l) + 4, math.ceil(b - t) + 4), 0)
        ImageDraw.Draw(img).text((x * SCALE - ox, base - oy), s, font=f, fill=255, anchor="ls")
        self._paint(ox, oy, np.asarray(img, np.float32) / 255)

    def to_image(self):
        return Image.fromarray(np.clip(self.px + 0.5, 0, 255).astype(np.uint8))


class ImageFactory:
    X4 = 4

    def __call__(self, w, h):
        return Surface(w, h)

    def load(self, path):
        im = Image.open(path).convert("RGBA")
        surf = Surface(im.width, im.height)
        big = np.asarray(im.resize((im.width * SCALE, im.height * SCALE), Image.LANCZOS), np.float32)
        surf.px = big[..., :3].copy()
        surf.mask = big[..., 3] / 255
        return surf


class FakeBadge:
    def __init__(self):
        self.ticks = 0
        self.battery = 82

    def mode(self, _mode):
        pass

    def battery_level(self):
        return self.battery

    def caselights(self, *_levels):
        pass

    def pressed(self, _button):
        return False

    def released(self, _button):
        return False


class FakeState:
    @classmethod
    def load(cls, name, store):
        pass

    @classmethod
    def save(cls, name, store):
        pass


def install_firmware():
    wifi = types.ModuleType("wifi")
    wifi.connect = lambda: True
    sys.modules["wifi"] = wifi

    color = types.SimpleNamespace(rgb=lambda r, g, b, a=255: (r, g, b, a))
    shape = types.SimpleNamespace(
        rectangle=lambda x, y, w, h: Shape("rect", x, y, w, h),
        rounded_rectangle=lambda x, y, w, h, r: Shape("rrect", x, y, w, h, r),
        circle=lambda x, y, r: Shape("circle", x, y, r),
        arc=lambda cx, cy, ri, ro, a0, a1: Shape("arc", cx, cy, ri, ro, a0, a1),
        line=lambda x1, y1, x2, y2, w: Shape("line", x1, y1, x2, y2, w),
        custom=lambda points, hole=None: Shape("custom", points, hole=hole),
        ALIGN_INNER=ALIGN_INNER, ALIGN_CENTER=ALIGN_CENTER, ALIGN_OUTER=ALIGN_OUTER,
        PATH_OPEN=PATH_OPEN, CAP_ROUND=CAP_ROUND, JOIN_ROUND=JOIN_ROUND,
    )
    brush = types.SimpleNamespace(gradient=Gradient, LINEAR=LINEAR, RADIAL=RADIAL)
    stubs = {
        "screen": Surface(W, H),
        "badge": FakeBadge(),
        "color": color,
        "shape": shape,
        "brush": brush,
        "image": ImageFactory(),
        "font": types.SimpleNamespace(load=lambda _path: None),
        "vec2": Vec2,
        "State": FakeState,
        "run": lambda _update: None,
        "HIRES": 1,
        "VSYNC": 2,
    }
    for number, name in enumerate(("A", "B", "C", "UP", "DOWN", "HOME"), 1):
        stubs["BUTTON_" + name] = number
    for name, value in stubs.items():
        setattr(builtins, name, value)


def load_app():
    sys.path.insert(0, APP_DIR)
    spec = importlib.util.spec_from_file_location("tuftcast_app", os.path.join(APP_DIR, "__init__.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules["tuftcast_app"] = module
    os.chdir(APP_DIR)  # like the firmware: bmc-logo.png is found relative to the app folder
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------------ sample data

PLACE = {"name": "Berlin", "region": "Berlin", "cc": "DE", "lat": 52.52, "lon": 13.41}
FIRST_DAY = datetime.date(2026, 6, 26)  # a Friday, a few days before the full moon

# What the weather does hour by hour from 15:00: clear to partly cloudy, an evening shower, a clear night.
HOUR_CODES = (2, 2, 3, 80, 81, 80, 3, 3, 1, 0, 0, 0, 0, 0, 1, 2, 2, 2, 1, 1, 1, 0, 0, 1)
HOUR_POP = (10, 10, 20, 45, 70, 60, 30, 15, 5, 0, 0, 0, 0, 0, 0, 5, 5, 10, 10, 10, 5, 5, 5, 10)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def sample_forecast(hour=15, code=None, temp=None, wind=None, hourly_codes=HOUR_CODES):
    """A reply shaped like Open-Meteo's. `code` and `temp` replace the current conditions."""
    start = datetime.datetime.combine(FIRST_DAY, datetime.time(hour))
    hours = [start + datetime.timedelta(hours=i) for i in range(24)]

    def day_hour(h):
        return 5 <= h <= 21

    def t_at(h):
        return 17.0 + 6.0 * math.cos((h - 15) / 24.0 * 2 * math.pi)

    def uv_at(h):
        return max(0.0, 7.4 * math.sin(math.pi * (h - 4.8) / 16.8)) if day_hour(h) else 0.0

    now_temp = t_at(hour) if temp is None else temp
    codes = list(hourly_codes) if hour == 15 and code is None else [2 if code is None else code] * 24
    raw = {
        "timezone": "Europe/Berlin",
        "timezone_abbreviation": "GMT+2",
        "elevation": 38.0,
        "current": {
            "time": iso(start),
            "temperature_2m": round(now_temp, 1),
            "relative_humidity_2m": 52,
            "apparent_temperature": round(now_temp - 1.2, 1),
            "is_day": 1 if day_hour(hour) else 0,
            "precipitation": 0.0,
            "weather_code": codes[0] if code is None else code,
            "cloud_cover": 45,
            "pressure_msl": 1013.6,
            "wind_speed_10m": 14.4 if wind is None else wind,
            "wind_direction_10m": 250,
            "wind_gusts_10m": 27.0,
            "uv_index": round(uv_at(hour), 1),
        },
        "hourly": {
            "time": [iso(h) for h in hours],
            "temperature_2m": [round(t_at(h.hour) + (now_temp - t_at(hour)), 1) for h in hours],
            "precipitation_probability": list(HOUR_POP),
            "weather_code": codes,
            "is_day": [1 if day_hour(h.hour) else 0 for h in hours],
            "wind_speed_10m": [round(14 + 6 * math.sin(i / 5.0), 1) for i in range(24)],
            "relative_humidity_2m": [round(52 + 30 * (1 - math.cos((h.hour - 15) / 24.0 * 2 * math.pi)) / 2) for h in hours],
            "pressure_msl": [round(1013.6 - i * 0.18, 1) for i in range(24)],
            "cloud_cover": [45, 50, 70, 90, 95, 85, 60, 40, 20, 10, 5, 5, 5, 5, 10, 25, 30, 35, 20, 15, 10, 5, 5, 15],
            "uv_index": [round(uv_at(h.hour), 1) for h in hours],
        },
        "daily": {
            "time": [(FIRST_DAY + datetime.timedelta(days=i)).isoformat() for i in range(7)],
            "weather_code": [2, 80, 3, 1, 0, 0, 61],
            "temperature_2m_max": [23.4, 19.1, 18.2, 21.5, 25.3, 27.0, 22.4],
            "temperature_2m_min": [12.1, 11.4, 10.2, 10.0, 12.6, 14.2, 13.0],
            "sunrise": ["%sT04:%02d" % ((FIRST_DAY + datetime.timedelta(days=i)).isoformat(), 49 + i) for i in range(7)],
            "sunset": ["%sT21:%02d" % ((FIRST_DAY + datetime.timedelta(days=i)).isoformat(), 33 - i // 3) for i in range(7)],
            "uv_index_max": [7.4, 4.2, 3.1, 6.0, 7.5, 7.6, 4.5],
            "precipitation_sum": [2.4, 5.2, 0.8, 0.0, 0.0, 0.0, 6.1],
            "precipitation_probability_max": [70, 85, 45, 5, 0, 5, 75],
            "wind_speed_10m_max": [24.0, 31.0, 28.0, 16.0, 14.0, 15.0, 27.0],
        },
    }
    return raw


# Name, weather code, hour, temperature, wind, humidity, rain chance
SKIES = (
    ("clear-day", 0, 15, 26.0, 9.0, 38, 0),
    ("partly-cloudy-day", 2, 15, 22.0, 14.0, 52, 20),
    ("overcast", 3, 15, 17.0, 16.0, 71, 30),
    ("fog", 45, 7, 9.0, 4.0, 96, 10),
    ("drizzle", 53, 15, 14.0, 12.0, 84, 65),
    ("rain", 63, 15, 13.0, 22.0, 90, 90),
    ("storm", 95, 15, 19.0, 38.0, 80, 85),
    ("snow", 73, 15, -2.0, 11.0, 88, 80),
    ("clear-night", 0, 23, 15.0, 7.0, 62, 0),
    ("rain-night", 63, 23, 11.0, 18.0, 92, 85),
)


def sky_forecast(code, hour, temp, wind, humidity, pop):
    """The sample forecast with today's numbers changed to fit one kind of sky."""
    raw = sample_forecast(hour=hour, code=code, temp=temp, wind=wind)
    raw["current"]["relative_humidity_2m"] = humidity
    raw["daily"]["temperature_2m_max"][0] = round(temp + 3)
    raw["daily"]["temperature_2m_min"][0] = round(temp - 7)
    raw["daily"]["precipitation_probability_max"][0] = pop
    return raw


# --------------------------------------------------------------------- driver

class Studio:
    T0 = 600000  # the badge clock when the forecast arrives; the clouds and rain are placed from it
    NOW = 3500  # how long after that the picture is taken

    def __init__(self):
        install_firmware()
        self.mod = load_app()
        self.app = self.mod.app
        self.pg = self.mod.pg
        self.mod.SSID = "Home Wi-Fi"
        self.screen = builtins.screen
        self.badge = builtins.badge

    def snap(self, raw, page=0, sub=0, loc=0):
        app, badge = self.app, self.badge
        badge.ticks = self.T0
        app.loc = loc
        app.show(raw, PLACE, False)
        app.start_at = None
        app.job = None
        app.failed = False
        app.error = None
        app.toast_msg = ""
        app.toast_at = -10000
        app.page, app.sub = page, sub
        app.enter_t = app.sub_t = self.T0 - 10000
        app.battery_at = self.T0
        app.battery = badge.battery
        badge.ticks = self.T0 + self.NOW
        app.signal_at = badge.ticks
        app.signal = 3
        app.update()
        return self.screen.to_image()

    def splash(self):
        return self._empty(lambda t: self.pg.splash("Finding your location...", t))

    def failure(self):
        return self._empty(lambda t: self.pg.failure("Can't get the weather", "Could not find your location", t))

    def _empty(self, draw):
        app = self.app
        app.scene.set(self.mod.td.PARTLY, True)
        app.scene.draw(self.T0 + self.NOW)
        draw(self.T0 + self.NOW)
        return self.screen.to_image()


def slug(text):
    return text.lower().replace(" & ", "-").replace(" ", "-")


def screens(studio, raw):
    """(file name, image, is it a page's main view) for every page and every view UP steps through.

    Files are named page number, then a letter for each view UP steps to: 03a, 03b, 03c...
    """
    app, pg = studio.app, studio.pg
    app.show(raw, PLACE, False)
    wx = app.wx
    days = len(wx.d_max)
    views = {  # what each view of each page is called; "" for a page's own name
        0: ["", "outlook"],
        1: ["temperature", "rain-chance"],
        2: ["overview"] + [slug(wx.long_day(i)) for i in range(days)],
        3: ["overview", "wind", "humidity", "uv-index", "pressure", "clouds", "rain-chance"],
        4: [slug(wx.long_day(i)) for i in range(days)],
        5: ["", "weather-lights", "buttons", "buy-me-a-coffee"],
    }
    yield "00a-loading", studio.splash(), False
    yield "00b-no-connection", studio.failure(), False
    for page, name in enumerate(pg.PAGE_NAMES):
        assert pg.modes(page, wx) == len(views[page]), name
        for sub, view in enumerate(views[page]):
            file = "%02d%s-%s" % (page + 1, chr(ord("a") + sub), slug(name))
            yield (file + "-" + view if view else file), studio.snap(raw, page, sub), sub == 0


def overview(images):
    """The six main screens in a grid."""
    cols, gap = 3, 24
    w, h = images[0].size
    sheet = Image.new("RGB", (cols * w + (cols + 1) * gap, 2 * h + 3 * gap), (18, 22, 32))
    for i, im in enumerate(images):
        sheet.paste(im, (gap + (i % cols) * (w + gap), gap + (i // cols) * (h + gap)))
    return sheet


def save(im, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, optimize=True)
    print(os.path.relpath(path, ROOT))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--font", help="TrueType font to draw with (Mona Sans Medium is what the badge uses)")
    ap.add_argument("--out", default=os.path.join(ROOT, "mockups"), help="output folder (default: mockups/)")
    args = ap.parse_args()

    Fonts.path = args.font or next((f for f in FALLBACK_FONTS if os.path.exists(f)), None)
    if Fonts.path is None or not os.path.exists(Fonts.path):
        sys.exit("No font found: pass --font /path/to/MonaSans-Medium.ttf")
    if not args.font:
        print("note: no --font given, using %s so text widths will differ from the badge" % Fonts.path)

    studio = Studio()
    mains = []
    for name, im, main_view in screens(studio, sample_forecast()):
        save(im, os.path.join(args.out, "screens", name + ".png"))
        if main_view:
            mains.append(im)
    save(overview(mains), os.path.join(args.out, "overview.png"))

    for i, (name, *conditions) in enumerate(SKIES, 1):
        save(studio.snap(sky_forecast(*conditions)), os.path.join(args.out, "skies", "%02d-%s.png" % (i, name)))


if __name__ == "__main__":
    main()
