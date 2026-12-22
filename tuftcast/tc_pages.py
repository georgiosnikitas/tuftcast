"""Screens and chrome for tuftcast. Every page draws into the body area
(x 12..298, y 32..212) and is handed a Ctx describing what to show."""

import math

import tc_coffee
import tc_data as td
from tc_art import (
    W, H, TAU, rgb, lerp, icon, sun, moon_points, card, pill, disc, arc, gauge,
    put, put_r, put_c, put_temp, temp_width, degree, fit, text_w,
    TEXT, DIM, FAINT, TRACK, WHITE,
    SUN_BODY, GOOD, WARN, HOT, BAD, VIOLET, COOL, MOON_DARK, MOON_RIM,
)

BX0 = 12
BX1 = 298
BY0 = 32
BY1 = 212
BW = BX1 - BX0

PAGE_NAMES = ("Now", "Hourly", "Week", "Details", "Sun & Moon", "Location")
LOCATION_VIEWS = 4  # the place itself, then weather lights, buttons and the coffee link


def modes(page, wx):
    """How many views the UP button cycles through on a page."""
    days = len(wx.d_max)
    return (2, 2, days + 1, 7, days, LOCATION_VIEWS)[page]


class Ctx:
    """Everything a page needs to draw itself."""

    def __init__(self):
        self.wx = None
        self.imp = False
        self.h24 = True
        self.t = 0
        self.e = 1.0  # 0..1 eased progress of the page's entrance animation
        self.se = 1.0  # the same for the view UP just switched to (never ahead of e)
        self.sub = 0  # which view of the page UP has selected
        self.source = ""
        self.updated = ""
        self.battery = 0
        self.weather_lights = True
        self.ssid = ""


_brushes = {}


def _brush(name):
    """Gradient brushes are costly to build, so each is made once."""
    b = _brushes.get(name)
    if b is None:
        if name == "week":
            b = brush.gradient(brush.LINEAR, 184, 0, 252, 0, [(0, rgb(0x5CC8FF)), (0.5, rgb(0xFFD25A)), (1, rgb(0xFF7A3D))])
        elif name == "scrim":
            b = brush.gradient(brush.LINEAR, 0, 200, 0, H, [(0, rgb(0x040A18, 0)), (1, rgb(0x040A18, 170))])
        else:
            raise KeyError(name)
        _brushes[name] = b
    return b


def _area_brush(top, bottom, tint):
    key = (top, bottom, tint)
    b = _brushes.get(key)
    if b is None:
        b = brush.gradient(brush.LINEAR, 0, top, 0, bottom, [(0, rgb(tint, 120)), (1, rgb(tint, 0))])
        _brushes[key] = b
    return b


def hhmm(minutes, h24):
    if minutes is None:
        return "--:--"
    minutes = int(minutes) % 1440
    h, m = divmod(minutes, 60)
    if h24:
        return "%02d:%02d" % (h, m)
    return "%d:%02d%s" % (h % 12 or 12, m, "p" if h >= 12 else "a")


hour_text = td.hour_text


# --------------------------------------------------------------------- chrome

_PIN = []
for _i in range(0, 25):
    _a = math.radians(121.7 - _i * (243.4 / 24))
    _PIN.append((math.sin(_a) * 5.0, -math.cos(_a) * 5.0))
_PIN.append((0.0, 9.5))
_HOLE = [(math.sin(a * TAU / 10) * 2.0, -math.cos(a * TAU / 10) * 2.0) for a in range(10)]


def _pin(cx, cy):
    outline = [vec2(cx + x, cy + y) for x, y in _PIN]
    hole = [vec2(cx + x, cy + y) for x, y in _HOLE]
    screen.pen = TEXT
    screen.shape(shape.custom(outline, hole))


def battery_glyph(x, cy, level):
    colour = GOOD if level > 30 else (WARN if level > 15 else BAD)
    screen.pen = DIM
    screen.shape(shape.rounded_rectangle(x, cy - 5, 19, 10, 2.5).stroke(1, shape.ALIGN_INNER))
    screen.shape(shape.rounded_rectangle(x + 19.5, cy - 2, 2, 4, 1))
    if level > 0:
        fill = max(1.0, 15 * level / 100.0)
        screen.pen = colour
        screen.shape(shape.rounded_rectangle(x + 2, cy - 3, fill, 6, 1.2))


def wifi_glyph(cx, cy, bars):
    base = cy + 5
    disc(cx, base, 1.25, TEXT if bars else FAINT)
    for i in range(3):
        radius = 4 + 3 * i
        arc(cx, base, radius - 1.5, radius, 312, 408, TEXT if i < bars else FAINT)


def header(city, clock_text, battery, signal):
    cy = 15
    right = put_r(clock_text, BX1, cy, 16) - 10 if clock_text else BX1
    battery_x = put_r("%d%%" % battery, right, cy, 12) - 26
    battery_glyph(battery_x, cy, battery)
    wifi_x = battery_x - 17
    wifi_glyph(wifi_x, cy, signal)
    _pin(19, cy - 1)
    put(fit(city, 16, min(175, wifi_x - 50)), 31, cy, 16)


def _tri(cx, cy, up, alpha):
    d = -1 if up else 1
    screen.pen = rgb(0xFFFFFF, alpha)
    screen.shape(shape.custom([vec2(cx - 4.5, cy - 2.2 * d), vec2(cx + 4.5, cy - 2.2 * d), vec2(cx, cy + 2.8 * d)]))


def dots(index, count, deeper=False):
    """Page indicator. The first page sits at the top so DOWN moves the marker down.
    The arrows above and below say what UP and DOWN do; UP lights up once a page is dived into."""
    cx = 309
    top = 120 - (count - 1) * 7
    for i in range(count):
        cy = top + i * 14
        if i == index:
            screen.pen = WHITE
            screen.shape(shape.rounded_rectangle(cx - 2.5, cy - 6, 5, 12, 2.5))
        else:
            screen.pen = rgb(0xFFFFFF, 95)
            screen.shape(shape.circle(cx, cy, 2))
    _tri(cx, top - 15, True, 235 if deeper else 90)
    _tri(cx, top + (count - 1) * 14 + 15, False, 90)


def pips(cx, cy, count, index, gap=9):
    """A row of small markers showing which of `count` views is on screen."""
    x = cx - (count - 1) * gap / 2.0
    for i in range(count):
        if i == index:
            screen.pen = WHITE
            screen.shape(shape.rounded_rectangle(x + i * gap - 4, cy - 2, 8, 4, 2))
        else:
            screen.pen = rgb(0xFFFFFF, 90)
            screen.shape(shape.circle(x + i * gap, cy, 1.8))


def _chart(vals, lo, hi, x0, x1, top, bottom, floor, e, tint=0x9AD8FF, line=WHITE, dot=SUN_BODY):
    """A line with a soft fill under it, drawn in left to right as e grows.
    Returns the (x, y) of every point."""
    n = len(vals)
    span = max(hi - lo, 0.001)
    pts = []
    for i in range(n):
        v = min(max(vals[i], lo), hi)
        pts.append((x0 + (x1 - x0) * i / (n - 1), bottom - (v - lo) / span * (bottom - top)))

    shown = e * (n - 1)
    whole = int(shown)
    path = [vec2(px, py) for px, py in pts[: whole + 1]]
    if whole < n - 1:
        (ax, ay), (bx, by) = pts[whole], pts[whole + 1]
        f = shown - whole
        path.append(vec2(lerp(ax, bx, f), lerp(ay, by, f)))
    if len(path) >= 2:
        area = path + [vec2(path[-1].x, floor), vec2(path[0].x, floor)]
        screen.pen = _area_brush(top, bottom, tint)
        screen.shape(shape.custom(area))
        screen.pen = line
        screen.shape(shape.custom(path).stroke(2, shape.PATH_OPEN | shape.CAP_ROUND | shape.JOIN_ROUND))
    disc(pts[0][0], pts[0][1], 3.5, dot)
    return pts


def _key(x, cy, letter):
    disc(x, cy, 8, rgb(0xFFFFFF, 46))
    put_c(letter, x, cy, 11, WHITE)


def _keys(imp, busy, stale, next_city, t, cy, lights=False):
    _key(21, cy, "A")
    if lights:
        put("Toggle", 34, cy, 13, DIM)
    else:
        x = put("to ", 34, cy, 13, DIM)
        x = degree(x, cy, 13, DIM)
        put("C" if imp else "F", x, cy, 13, DIM)

    _key(118, cy, "B")
    if busy:
        label = "Updating" + "." * (1 + int(t / 350) % 3)
    elif stale:
        label = "Retry"
    else:
        label = "Refresh"
    put(label, 131, cy, 13, WHITE if busy else DIM)

    if next_city:
        name = fit(next_city, 13, 82)
        w = text_w(name, 13)
        _key(BX1 - w - 17, cy, "C")
        put(name, BX1 - w, cy, 13, DIM)


NOTE_MS = 3200
_FADE = 130.0


def _fades(age):
    """(hints alpha, note alpha) as 0..1: the hints fade out, the note shows, then the hints fade back in."""
    if age < 0 or age >= NOTE_MS:
        return 1.0, 0.0
    f = _FADE
    hints_a = 1 - age / f if age < f else (0.0 if age < NOTE_MS - f else (age - (NOTE_MS - f)) / f)
    if age < f:
        note_a = 0.0
    elif age < 2 * f:
        note_a = (age - f) / f
    elif age < NOTE_MS - 2 * f:
        note_a = 1.0
    elif age < NOTE_MS - f:
        note_a = (NOTE_MS - f - age) / f
    else:
        note_a = 0.0
    return hints_a, note_a


def hints(imp, busy, stale, next_city, t, note=None, age=0, lights=False):
    """Bottom bar naming what A, B and C do right now. A short note replaces it for a moment."""
    screen.pen = _brush("scrim")
    screen.shape(shape.rectangle(0, 200, W, H - 200))
    cy = 227

    hints_a, note_a = _fades(age) if note else (1.0, 0.0)
    if hints_a > 0:
        screen.alpha = int(255 * hints_a)
        _keys(imp, busy, stale, next_city, t, cy, lights)
    if note_a > 0:
        screen.alpha = int(255 * note_a)
        w = text_w(note, 13) + 32
        x = (W - w) / 2
        screen.pen = rgb(0xFFFFFF, 40)
        screen.shape(shape.rounded_rectangle(x, cy - 13, w, 26, 13))
        screen.pen = rgb(0xFFFFFF, 60)
        screen.shape(shape.rounded_rectangle(x, cy - 13, w, 26, 13).stroke(1, shape.ALIGN_INNER))
        put_c(note, W / 2, cy, 13, WHITE)
    screen.alpha = 255


def wrap(text, size, max_w, max_lines=2):
    words = text.split(" ")
    lines = []
    line = ""
    for word in words:
        trial = word if not line else line + " " + word
        if text_w(trial, size) <= max_w or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    lines.append(line)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = fit(lines[-1] + "...", size, max_w)
    return lines


def splash(status, t):
    icon(td.PARTLY, True, 160, 90, 96, t)
    put_c("tuftcast", 160, 150, 34)
    put_c(status, 160, 184, 13, DIM)
    pill(110, 206, 100, 4, TRACK)
    x = 110 + 70 * (0.5 + 0.5 * math.sin(t / 380.0))
    pill(x, 206, 30, 4, WHITE)


def failure(title, detail, t, action="Press B to try again"):
    icon(td.FOG, False, 160, 84, 90, t)
    put_c(title, 160, 142, 20)
    y = 166
    for line in wrap(detail, 13, 270):
        put_c(line, 160, y, 13, DIM)
        y += 17
    put_c(action, 160, 208, 13, WHITE)


# ---------------------------------------------------------------------- pages

def _stat(x, y, w, label, value, unit, e):
    dy = (1 - e) * 12
    card(x, y + dy, w, 42)
    put(label, x + 10, y + 12 + dy, 10, FAINT)
    xr = put(value, x + 10, y + 29 + dy, 17)
    if unit:
        put(unit, xr + 2, y + 31 + dy, 11, DIM)


def page_now(c):
    wx = c.wx
    imp = c.imp
    e = c.e

    s = str(td.temp(wx.temp, imp))
    size = 76 if len(s) <= 2 else 60
    cy = 78
    x = put(s, 14, cy, size)
    x = degree(x + 1, cy, size)
    put(td.temp_unit(imp), x + 1, cy - size * 0.2, 24, DIM)

    icon(wx.kind, wx.is_day, 236, 82, 110 * (0.75 + 0.25 * e), c.t)

    put(wx.label, 16, 124, 20)
    x = put("Feels like ", 16, 146, 13, DIM)
    x = put_temp(td.temp(wx.feels, imp), x, 146, 13, DIM)
    x = put("   H ", x, 146, 13, DIM)
    x = put_temp(td.temp(wx.d_max[0], imp), x, 146, 13, DIM)
    x = put("  L ", x, 146, 13, DIM)
    put_temp(td.temp(wx.d_min[0], imp), x, 146, 13, DIM)

    top = 166
    if c.sub == 1:
        _outlook(c)
        return
    se = c.se
    _stat(12, top, 90, "WIND " + td.compass(wx.wind_dir), str(td.speed(wx.wind, imp)), td.speed_unit(imp), se)
    _stat(110, top, 90, "HUMIDITY", str(int(wx.humidity)), "%", se)
    _stat(208, top, 90, "RAIN CHANCE", str(int(wx.d_pop[0])), "%", se)


_TONES = {
    "rain": COOL, "snow": rgb(0xCFE6FF), "storm": VIOLET, "hot": HOT,
    "cold": rgb(0x8FC8FF), "wind": rgb(0xA9B8FF), "sun": WARN, "calm": GOOD,
}


def _outlook(c):
    """UP on the Now screen: one wide card that says in words what the next day holds."""
    head, advice, tone = td.outlook(c.wx, c.h24)
    se = c.se
    y = 166 + (1 - se) * 12
    screen.alpha = int(255 * se)
    card(12, y, 286, 42)
    screen.pen = _TONES[tone]
    screen.shape(shape.rounded_rectangle(21, y + 8, 4, 26, 2))
    put(fit(head, 14, 250), 33, y + 14, 14)
    put(fit(advice, 12, 250), 33, y + 30, 12, DIM)
    screen.alpha = 255


def page_hourly(c):
    wx = c.wx
    imp = c.imp
    se = c.se
    h24 = c.h24
    n = len(wx.h_temp)
    rainy = c.sub == 1

    put("NEXT 24 HOURS", 16, 41, 11, FAINT)
    card(12, 52, 286, 74)
    colw = 286 / 6.0
    for i in range(6):
        idx = i * 4
        if idx >= n:
            break
        cx = 12 + colw * (i + 0.5)
        put_c("Now" if idx == 0 else hour_text(wx.h_hour[idx], h24), cx, 66, 11, FAINT if idx else WHITE)
        _, kind = td.describe(wx.h_code[idx])
        icon(kind, wx.h_day[idx], cx, 90, 30, 0)
        if rainy:
            pop = int(wx.h_pop[idx])
            put_c("%d%%" % pop, cx, 114, 15, COOL if pop >= 30 else DIM)
        else:
            v = td.temp(wx.h_temp[idx], imp)
            put_temp(v, cx - temp_width(v, 15) / 2, 114, 15)

    card(12, 132, 286, 80)
    x0 = 26
    x1 = 284
    top = 156
    bottom = 181
    if rainy:
        peak = max(wx.h_pop)
        at = wx.h_pop.index(peak)
        put("RAIN CHANCE", 22, 144, 10, FAINT)
        if peak < 5:
            put_r("No rain expected", 288, 144, 10, DIM)
        else:
            put_r("Peak %d%% %s" % (peak, "now" if at == 0 else "at " + hour_text(wx.h_hour[at], h24)), 288, 144, 10, DIM)
        pts = _chart(wx.h_pop, 0, 100, x0, x1, top, bottom, 190, se, 0x5CA8FF, COOL, COOL)
    else:
        lo = min(wx.h_temp)
        hi = max(wx.h_temp)
        put("TEMPERATURE", 22, 144, 10, FAINT)
        right = 288 - text_w("H ", 10) - text_w("  L ", 10) - temp_width(td.temp(hi, imp), 10) - temp_width(td.temp(lo, imp), 10)
        x = put("H ", right, 144, 10, DIM)
        x = put_temp(td.temp(hi, imp), x, 144, 10, DIM)
        x = put("  L ", x, 144, 10, DIM)
        put_temp(td.temp(lo, imp), x, 144, 10, DIM)
        span = max(hi - lo, 4.0)
        mid = (hi + lo) / 2
        pts = _chart(wx.h_temp, mid - span / 2, mid + span / 2, x0, x1, top, bottom, 190, se)
        for i in range(n):
            pop = wx.h_pop[i]
            if pop > 0:
                h = max(1.5, pop / 100.0 * 11 * se)
                screen.pen = rgb(0x7CC4FF, 190)
                screen.shape(shape.rounded_rectangle(pts[i][0] - 1.5, 197 - h, 3, h, 1.2))
    for i in (0, 6, 12, 18):
        if i < n:
            put_c("Now" if i == 0 else hour_text(wx.h_hour[i], h24), pts[i][0], 205, 9, FAINT)


def _cell(x, y, label, value, unit=None, colour=WHITE):
    put(label, x, y, 10, FAINT)
    xr = put(value, x, y + 19, 20, colour)
    if unit:
        put(unit, xr + 3, y + 21, 11, DIM)


def _day_detail(c):
    """UP on the Week screen: one day at a time, with everything we know about it."""
    wx = c.wx
    imp = c.imp
    se = c.se
    i = c.sub - 1

    card(12, 32, 286, 180)
    screen.alpha = int(255 * se)
    put(wx.long_day(i), 24, 56, 22)
    put(wx.date_text(i), 24, 78, 13, DIM)
    label, kind = td.describe(wx.d_code[i])
    put(fit(label, 15, 150), 24, 102, 15, rgb(0xFFFFFF, 225))
    icon(kind, True, 242, 86, 60 * (0.8 + 0.2 * se), c.t)
    pips(250, 44, len(wx.d_max), i)
    screen.alpha = 255

    screen.pen = rgb(0xFFFFFF, 26)
    screen.rectangle(24, 118, 262, 1)
    screen.alpha = int(255 * se)
    u = td.temp_unit(imp)
    hi = td.temp(wx.d_max[i], imp)
    lo = td.temp(wx.d_min[i], imp)
    pop = int(wx.d_pop[i])
    uv = wx.d_uv[i]

    put("HIGH", 24, 132, 10, FAINT)
    put_temp(hi, 24, 151, 20, WHITE, u)
    put("LOW", 118, 132, 10, FAINT)
    put_temp(lo, 118, 151, 20, WHITE, u)
    _cell(212, 132, "RAIN CHANCE", "%d%%" % pop, None, COOL if pop >= 30 else WHITE)

    _cell(24, 172, "RAIN", td.rain(wx.d_rain[i], imp), td.rain_unit(imp))
    _cell(118, 172, "UV MAX", "%d" % round(uv), None, _uv_colour(uv))
    _cell(212, 172, "WIND MAX", str(td.speed(wx.d_wind[i], imp)), td.speed_unit(imp))
    screen.alpha = 255


def page_week(c):
    if c.sub:
        _day_detail(c)
        return
    wx = c.wx
    imp = c.imp
    e = c.se
    n = len(wx.d_max)

    card(12, 32, 286, 180)
    lo = min(wx.d_min)
    hi = max(wx.d_max)
    span = max(hi - lo, 5.0)
    step = 164 / float(n)
    bx0 = 184
    bw = 68

    for i in range(n):
        cy = 40 + step * (i + 0.5)
        if i:
            screen.pen = rgb(0xFFFFFF, 16)
            screen.rectangle(22, int(cy - step / 2), 266, 1)
        put(wx.short_day(i), 22, cy, 14, WHITE if i == 0 else rgb(0xFFFFFF, 225))
        _, kind = td.describe(wx.d_code[i])
        icon(kind, True, 98, cy, 24, 0)
        if wx.d_pop[i] >= 20:
            put("%d%%" % wx.d_pop[i], 116, cy, 11, COOL)

        vmin = td.temp(wx.d_min[i], imp)
        vmax = td.temp(wx.d_max[i], imp)
        put_temp(vmin, 177 - temp_width(vmin, 14), cy, 14, DIM)
        put_temp(vmax, 258, cy, 14)

        screen.pen = TRACK
        screen.shape(shape.rounded_rectangle(bx0, cy - 2.5, bw, 5, 2.5))
        xl = bx0 + bw * (wx.d_min[i] - lo) / span
        xr = bx0 + bw * (wx.d_max[i] - lo) / span
        xr = max(xr, xl + 6)
        half = (xr - xl) / 2 * e
        centre = (xl + xr) / 2
        screen.pen = _brush("week")
        screen.shape(shape.rounded_rectangle(centre - half, cy - 2.5, half * 2, 5, 2.5))
        if i == 0:
            xn = bx0 + bw * (wx.temp - lo) / span
            disc(xn, cy, 4, rgb(0x0A1226, 200))
            disc(xn, cy, 2.6, WHITE)


def _needle(cx, cy, r, deg):
    a = math.radians(deg)
    sa = math.sin(a)
    ca = math.cos(a)
    tip = vec2(cx + sa * r * 0.78, cy - ca * r * 0.78)
    left = vec2(cx - ca * r * 0.2 - sa * r * 0.25, cy - sa * r * 0.2 + ca * r * 0.25)
    right = vec2(cx + ca * r * 0.2 - sa * r * 0.25, cy + sa * r * 0.2 + ca * r * 0.25)
    screen.pen = WHITE
    screen.shape(shape.custom([tip, right, left]))
    disc(cx, cy, 2, rgb(0x102040))


def _tile(col, row, label, e):
    x = BX0 + col * 98
    y = BY0 + row * 94
    card(x, y, 90, 86)
    put_c(label, x + 45, y + 12, 10, FAINT)
    return x + 45, y + 39


def _uv_colour(uv):
    if uv < 3:
        return GOOD
    if uv < 6:
        return WARN
    if uv < 8:
        return HOT
    if uv < 11:
        return BAD
    return VIOLET


def _focus(c):
    """UP on the Details screen: one measurement at a time with its next-24-hours trend."""
    wx = c.wx
    imp = c.imp
    se = c.se
    h24 = c.h24
    k = c.sub - 1
    n = len(wx.h_hour)

    if k == 0:
        name, vals, flat, tint = "WIND " + td.compass(wx.wind_dir), wx.h_wind, 4, 0xA9B8FF
        lo, hi = 0.0, max(20.0, max(vals) * 1.15)
        unit = td.speed_unit(imp)
        fmt = lambda v: str(td.speed(v, imp))
    elif k == 1:
        name, vals, flat, tint = "HUMIDITY", wx.h_hum, 8, 0x5CC8FF
        lo, hi = 0.0, 100.0
        unit = "%"
        fmt = lambda v: "%d" % v
    elif k == 2:
        name, vals, flat, tint = "UV INDEX", wx.h_uv, 1, 0xFFC93C
        lo, hi = 0.0, max(6.0, max(vals) * 1.15)
        unit = td.uv_label(vals[0])
        fmt = lambda v: "%d" % round(v)
    elif k == 3:
        name, vals, flat, tint = "PRESSURE", wx.h_press, 2, 0xA9B8FF
        lo, hi = min(vals) - 1.5, max(vals) + 1.5
        if hi - lo < 6:
            mid = (hi + lo) / 2
            lo, hi = mid - 3, mid + 3
        unit = td.pressure_unit(imp)
        fmt = lambda v: td.pressure(v, imp)
    elif k == 4:
        name, vals, flat, tint = "CLOUDS", wx.h_cloud, 15, 0xE6EEF8
        lo, hi = 0.0, 100.0
        unit = "%"
        fmt = lambda v: "%d" % v
    else:
        name, vals, flat, tint = "RAIN CHANCE", wx.h_pop, 15, 0x5CA8FF
        lo, hi = 0.0, 100.0
        unit = "%"
        fmt = lambda v: "%d" % v

    card(12, 32, 286, 180)
    put(name, 24, 47, 10, FAINT)
    screen.alpha = int(255 * se)
    pips(262, 47, 6, k)

    x = put(fmt(vals[0]), 24, 82, 34)
    put(unit, x + 4, 90, 14, DIM)
    word = td.trend(vals, flat)
    put_r(word, 286, 78, 15, WHITE if word == "Steady" else rgb(0xFFD25A))
    put_r("over the next 6 h", 286, 96, 10, FAINT)

    peak = max(vals)
    at = vals.index(peak)
    if peak < 0.5:
        summary = "None in the next 24 h"
    elif at == 0:
        summary = "Highest right now"
    else:
        tail = "" if k == 2 else (unit if unit == "%" else " " + unit)
        summary = "Peak %s%s at %s" % (fmt(peak), tail, hour_text(wx.h_hour[at], h24))
    put(summary, 24, 112, 12, DIM)
    screen.alpha = 255

    x0 = 26
    x1 = 284
    top = 128
    bottom = 172
    pts = _chart(vals, lo, hi, x0, x1, top, bottom, bottom + 4, se, tint, WHITE, SUN_BODY)
    screen.pen = rgb(0xFFFFFF, 40)
    screen.rectangle(x0, bottom + 4, x1 - x0, 1)
    if se * (n - 1) >= at and at > 0:
        disc(pts[at][0], pts[at][1], 4, rgb(0x0A1226, 200))
        disc(pts[at][0], pts[at][1], 2.6, WHITE)
    for i in (0, 6, 12, 18):
        if i < n:
            put_c("Now" if i == 0 else hour_text(wx.h_hour[i], h24), pts[i][0], 190, 9, FAINT)


def page_details(c):
    if c.sub:
        _focus(c)
        return
    wx = c.wx
    imp = c.imp
    e = c.se

    cx, cy = _tile(0, 0, "WIND " + td.compass(wx.wind_dir), e)
    cy -= 2
    screen.pen = TRACK
    screen.shape(shape.circle(cx, cy, 18).stroke(2, shape.ALIGN_INNER))
    for k in range(4):
        a = math.radians(k * 90)
        screen.pen = WHITE if k == 0 else FAINT
        screen.shape(shape.line(cx + math.sin(a) * 13, cy - math.cos(a) * 13, cx + math.sin(a) * 17, cy - math.cos(a) * 17, 2))
    _needle(cx, cy, 14, (wx.wind_dir + 180) * e)
    put_c("%d %s" % (td.speed(wx.wind, imp), td.speed_unit(imp)), cx, cy + 29, 12)
    put_c("gusts %d" % td.speed(wx.gust, imp), cx, cy + 42, 10, FAINT)

    hum = wx.humidity
    cx, cy = _tile(1, 0, "HUMIDITY", e)
    gauge(cx, cy, 20, hum / 100.0 * e, COOL)
    put_c("%d" % hum, cx, cy, 15)
    put_c("Dry" if hum < 30 else ("Comfortable" if hum < 60 else ("Humid" if hum < 80 else "Very humid")), cx, cy + 32, 11, DIM)

    cx, cy = _tile(2, 0, "UV INDEX", e)
    gauge(cx, cy, 20, wx.uv / 11.0 * e, _uv_colour(wx.uv))
    put_c("%d" % round(wx.uv), cx, cy, 15)
    put_c(td.uv_label(wx.uv), cx, cy + 32, 11, DIM)

    cx, cy = _tile(0, 1, "PRESSURE", e)
    gauge(cx, cy, 20, (wx.pressure - 980) / 70.0 * e, rgb(0xA9B8FF))
    put_c(td.pressure(wx.pressure, imp), cx, cy, 12 if not imp else 11)
    put_c(td.pressure_unit(imp), cx, cy + 32, 11, DIM)

    cl = wx.cloud
    cx, cy = _tile(1, 1, "CLOUDS", e)
    gauge(cx, cy, 20, cl / 100.0 * e, rgb(0xE6EEF8))
    put_c("%d" % cl, cx, cy, 15)
    put_c("Clear" if cl < 20 else ("Partly" if cl < 50 else ("Mostly" if cl < 85 else "Overcast")), cx, cy + 32, 11, DIM)

    pop = wx.d_pop[0]
    cx, cy = _tile(2, 1, "RAIN TODAY", e)
    gauge(cx, cy, 20, pop / 100.0 * e, rgb(0x5CA8FF))
    put_c("%d" % pop, cx, cy, 15)
    put_c("%s %s" % (td.rain(wx.d_rain[0], imp), td.rain_unit(imp)), cx, cy + 32, 11, DIM)


def page_sun(c):
    wx = c.wx
    h24 = c.h24
    e = c.se
    day = c.sub
    n = len(wx.d_rise)

    card(12, 32, 188, 180)
    put("SUN", 24, 47, 10, FAINT)
    if day:
        put(wx.long_day(day).upper(), 24 + text_w("SUN  ", 10), 47, 10, WHITE)
    else:
        put("TODAY", 24 + text_w("SUN  ", 10), 47, 10, WHITE)
    pips(160, 47, n, day, 8)
    ax, ay, r = 106, 148, 70
    arc(ax, ay, r - 2, r, 270, 450, TRACK, True)
    rise = wx.d_rise[day]
    sset = wx.d_set[day]
    f = 0.5
    if day == 0:
        f = 0.0
        if rise is not None and sset is not None and sset > rise:
            f = (wx.clock - rise) / float(sset - rise)
    up = day == 0 and 0 <= f <= 1
    fe = min(1.0, max(0.0, f)) * e
    if day:
        arc(ax, ay, r - 2, r, 270, 270 + 180 * e, rgb(0xFFC93C, 90), True)
    elif fe > 0.005:
        arc(ax, ay, r - 2, r, 270, 270 + 180 * fe, rgb(0xFFC93C, 210), True)
    screen.pen = rgb(0xFFFFFF, 40)
    screen.rectangle(ax - r - 10, ay, 2 * r + 20, 1)
    a = math.radians(270 + 180 * fe)
    px = ax + math.sin(a) * (r - 1)
    py = ay - math.cos(a) * (r - 1)
    if up:
        sun(px, py, 7, c.t, True)
    elif day:
        disc(px, py, 6, rgb(0xFFC93C, 120))
    else:
        disc(px, py, 5, rgb(0xFFFFFF, 90))

    daylight = (sset - rise) if (rise is not None and sset is not None) else 0
    put_c("SUNRISE", 50, 165, 10, FAINT)
    put_c(hhmm(rise, h24), 50, 182, 15)
    put_c("DAYLIGHT", 106, 165, 10, FAINT)
    put_c(td.duration(daylight), 106, 182, 15)
    put_c("SUNSET", 162, 165, 10, FAINT)
    put_c(hhmm(sset, h24), 162, 182, 15)
    if day:
        status = wx.date_text(day)
    else:
        status = "Sun is up" if up else ("Before sunrise" if f < 0 else "After sunset")
    put_c(status, 106, 202, 10, DIM)

    phase = wx.moon_on(day)
    card(208, 32, 90, 180)
    put_c("MOON", 253, 47, 10, FAINT)
    mx, my, mr = 253, 96, 28
    disc(mx, my, mr, MOON_DARK)
    screen.pen = MOON_RIM
    screen.shape(shape.circle(mx, my, mr).stroke(1, shape.ALIGN_INNER))
    screen.pen = rgb(0xF1EDD2)
    screen.shape(shape.custom(moon_points(mx, my, mr - 0.5, phase * e)))
    name = td.moon_name(phase)
    lines = name.split(" ")
    if len(lines) == 1:
        put_c(lines[0], 253, 148, 13)
    else:
        put_c(lines[0], 253, 141, 13)
        put_c(" ".join(lines[1:]), 253, 156, 13)
    put_c("%d%%" % int(td.moon_illumination(phase) * 100 + 0.5), 253, 183, 20)
    put_c("illuminated", 253, 200, 10, FAINT)


def _extra_pips(c, edge):
    """Which of the Location screen's extra views UP has selected, as dots in the top right
    corner of the card whose right edge is at `edge` (as the Details screen does)."""
    count = LOCATION_VIEWS - 1
    pips(edge - 13.5 - (count - 1) * 4.5, 47, count, c.sub - 1)


_HELP = (
    ("UP", "More on this screen"),
    ("DOWN", "Next screen (hold: back)"),
    ("A", "Units / toggle lights"),
    ("B", "Refresh now"),
    ("C", "Next place"),
    ("HOME", "Back to the menu"),
)


def _help(c):
    """A reminder of what every button does."""
    se = c.se
    card(12, 32, 286, 180)
    put("BUTTONS", 24, 47, 10, FAINT)
    _extra_pips(c, BX1)
    for i, (key, what) in enumerate(_HELP):
        cy = 70 + i * 23
        screen.alpha = int(255 * min(1.0, max(0.0, se * 2.2 - i * 0.2)))
        pill(24, cy - 9, 48, 18, rgb(0xFFFFFF, 40))
        put_c(key, 48, cy, 11)
        put(what, 84, cy, 13, DIM)
    screen.alpha = 255


QR_PX = 4
QR_QUIET = 4  # blank modules around the code, which scanners need to find its edges
QR_SIDE = (tc_coffee.SIZE + 2 * QR_QUIET) * QR_PX
_QR_INK = rgb(0x0B0F1A)
_BMC_YELLOW = 0xFFDD00
_BMC_INK = rgb(0x0D0C22)

_logo = []  # the Buy Me a Coffee cup, loaded the first time it is shown
_qr = []  # the code's dark modules as runs, worked out the first time it is shown


def qr_runs(rows, size):
    """The dark modules of a QR matrix as horizontal runs: (column, row, length)."""
    runs = []
    for y in range(size):
        row = rows[y]
        x = 0
        while x < size:
            if row >> (size - 1 - x) & 1:
                start = x
                while x < size and row >> (size - 1 - x) & 1:
                    x += 1
                runs.append((start, y, x - start))
            else:
                x += 1
    return runs


def _cup():
    """The logo image, or None when the file is missing or won't load."""
    if not _logo:
        try:
            _logo.append(image.load("bmc-logo.png"))
        except Exception:  # noqa: BLE001 - the screen works fine without the picture
            _logo.append(None)
    return _logo[0]


def _step(se, i):
    """Fades the i-th element in while the view enters."""
    return int(255 * min(1.0, max(0.0, se * 2.2 - i * 0.25)))


def _coffee(c):
    """Say thanks with a coffee."""
    se = c.se
    qx = BX1 - QR_SIDE
    qy = BY0 + 3
    gap = 8
    cx = (BX0 + qx - gap) / 2  # middle of the card on the left
    inner = qx - gap - BX0 - 24

    screen.alpha = _step(se, 0)
    card(BX0, qy, qx - gap - BX0, QR_SIDE)
    _extra_pips(c, qx - gap)
    pill(cx - 28, qy + 8, 56, 66, rgb(0xFFFFFF), 10)
    cup = _cup()
    if cup is not None:
        screen.blit(cup, int(cx - cup.width / 2), qy + 8 + (66 - cup.height) // 2)
    put_c("Buy me", cx, qy + 92, 15)
    put_c("a coffee", cx, qy + 109, 15)
    for i, line in enumerate(wrap("Scan to say thanks", 11, inner)):
        put_c(line, cx, qy + 128 + i * 13, 11, DIM)

    screen.alpha = _step(se, 1)
    screen.pen = rgb(0xFFFFFF)
    screen.shape(shape.rounded_rectangle(qx, qy, QR_SIDE, QR_SIDE, 10))
    if not _qr:
        _qr.extend(qr_runs(tc_coffee.ROWS, tc_coffee.SIZE))
    screen.pen = _QR_INK
    x0 = qx + QR_QUIET * QR_PX
    y0 = qy + QR_QUIET * QR_PX
    for col, row, n in _qr:
        screen.rectangle(x0 + col * QR_PX, y0 + row * QR_PX, n * QR_PX, QR_PX)

    screen.alpha = _step(se, 2)
    pill(BX0, BY1 - 22, BW, 22, rgb(_BMC_YELLOW))
    put_c(fit(tc_coffee.URL.split("://", 1)[-1], 13, BW - 20), (BX0 + BX1) / 2, BY1 - 11, 13, _BMC_INK)
    screen.alpha = 255


def _light_settings(c):
    card(12, 32, 286, 180)
    put("WEATHER LIGHTS", 24, 47, 10, FAINT)
    _extra_pips(c, BX1)
    put("On" if c.weather_lights else "Off", 24, 87, 30)
    for i, line in enumerate(wrap("Soft case lights reflect the current weather.", 13, 240)):
        put(line, 24, 123 + i * 18, 13, DIM)
    put("Press A to turn off" if c.weather_lights else "Press A to turn on", 24, 181, 13)


def page_info(c):
    if c.sub == 1:
        _light_settings(c)
        return
    if c.sub == 2:
        _help(c)
        return
    if c.sub == 3:
        _coffee(c)
        return
    wx = c.wx
    p = wx.place

    card(12, 32, 286, 180)
    put(fit(p["name"], 22, 250), 24, 52, 22)
    where = ", ".join(v for v in (p.get("region"), p.get("cc")) if v)
    put(fit(where, 13, 250), 24, 74, 13, DIM)
    screen.pen = rgb(0xFFFFFF, 26)
    screen.rectangle(24, 87, 262, 1)

    rows = (
        ("Coordinates", "%.2f, %.2f" % (p["lat"], p["lon"])),
        ("Location from", c.source),
        ("Timezone", wx.timezone or "-"),
        ("Updated", c.updated),
        ("Battery", "%d%%" % c.battery),
        ("Wi-Fi", fit(c.ssid or "-", 13, 150)),
    )
    for i, (k, v) in enumerate(rows):
        cy = 101 + i * 19
        put(k, 24, cy, 12, FAINT)
        put_r(v, 286, cy, 13)


PAGES = (page_now, page_hourly, page_week, page_details, page_sun, page_info)
