"""Drawing layer for tufycast: colours, text, glass cards, weather icons and the
animated backdrop. Everything draws into the global `screen` unless noted."""

import math

import tc_data as td

W = 320
H = 240
TAU = math.pi * 2


def rgb(h, a=255):
    return color.rgb((h >> 16) & 255, (h >> 8) & 255, h & 255, a)


def lerp(a, b, t):
    return a + (b - a) * t


def ease(t):
    """Ease-out cubic over 0..1."""
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    t = 1 - t
    return 1 - t * t * t


# ------------------------------------------------------------------- colours

WHITE = rgb(0xFFFFFF)
TEXT = rgb(0xFFFFFF)
DIM = rgb(0xFFFFFF, 175)
FAINT = rgb(0xFFFFFF, 105)
TRACK = rgb(0xFFFFFF, 38)
CARD = rgb(0x081224, 88)
CARD_EDGE = rgb(0xFFFFFF, 34)
SCRIM = rgb(0x050B18, 110)
SUN_BODY = rgb(0xFFC93C)
SUN_HI = rgb(0xFFE27A)
SUN_RAY = rgb(0xFFD25A)
SUN_GLOW_A = rgb(0xFFD25A, 26)
SUN_GLOW_B = rgb(0xFFD25A, 44)
MOON = rgb(0xF1EDD2)
MOON_DARK = rgb(0x0A1230, 150)
MOON_RIM = rgb(0xFFFFFF, 60)
CLOUD = rgb(0xFFFFFF)
CLOUD_SHADE = rgb(0xC6D3E4)
CLOUD_BACK = rgb(0xB4C3D6)
STORM_CLOUD = rgb(0x8E9BB3)
STORM_SHADE = rgb(0x6A7790)
RAIN_DROP = rgb(0x7CC4FF)
SNOW_FLAKE = rgb(0xFFFFFF)
BOLT = rgb(0xFFD84A)
GOOD = rgb(0x5BD68A)
WARN = rgb(0xFFC93C)
HOT = rgb(0xFF8A3D)
BAD = rgb(0xFF5A5F)
VIOLET = rgb(0xB57CFF)
COOL = rgb(0x5CC8FF)
WARM = rgb(0xFFB347)

_DAY = {
    td.CLEAR: (0x2A86E0, 0x7CCBFF),
    td.PARTLY: (0x3B86CC, 0x9CC9EC),
    td.CLOUDY: (0x5B7FA6, 0xA9BDD0),
    td.FOG: (0x808B95, 0xB9BEC2),
    td.DRIZZLE: (0x4C6580, 0x8AA0B4),
    td.RAIN: (0x3D4F66, 0x6F8296),
    td.SNOW: (0x6F86A3, 0xC9D6E6),
    td.STORM: (0x2A2540, 0x55507A),
}

_NIGHT = {
    td.CLEAR: (0x070B26, 0x2A2F68),
    td.PARTLY: (0x0D1432, 0x333A6E),
    td.CLOUDY: (0x151B2E, 0x39435C),
    td.FOG: (0x1C222C, 0x434B57),
    td.DRIZZLE: (0x0F1624, 0x2A3A50),
    td.RAIN: (0x0C1320, 0x253448),
    td.SNOW: (0x1B2438, 0x4A5A78),
    td.STORM: (0x14112A, 0x34305A),
}


def theme(kind, day):
    return (_DAY if day else _NIGHT).get(kind, _DAY[td.CLOUDY])


def _mix_int(a, b, t):
    r = int(lerp((a >> 16) & 255, (b >> 16) & 255, t))
    g = int(lerp((a >> 8) & 255, (b >> 8) & 255, t))
    bl = int(lerp(a & 255, b & 255, t))
    return (r << 16) | (g << 8) | bl


# ---------------------------------------------------------------------- text

_heights = {}


def text_h(size):
    h = _heights.get(size)
    if h is None:
        h = _heights[size] = screen.measure_text("Hg", size)[1]
    return h


def text_w(s, size):
    return screen.measure_text(s, size)[0]


def put(s, x, cy, size, pen=None):
    """Left-aligned text, vertically centred on cy. Returns its right edge."""
    screen.pen = pen or TEXT
    screen.text(s, x, cy - text_h(size) / 2, size)
    return x + text_w(s, size)


def put_r(s, x, cy, size, pen=None):
    """Right-aligned text ending at x."""
    w = text_w(s, size)
    screen.pen = pen or TEXT
    screen.text(s, x - w, cy - text_h(size) / 2, size)
    return x - w


def put_c(s, cx, cy, size, pen=None):
    w = text_w(s, size)
    screen.pen = pen or TEXT
    screen.text(s, cx - w / 2, cy - text_h(size) / 2, size)


def fit(s, size, max_w):
    """Trims a string with an ellipsis so it is at most max_w wide."""
    if text_w(s, size) <= max_w:
        return s
    while len(s) > 1 and text_w(s + "...", size) > max_w:
        s = s[:-1]
    return s.rstrip() + "..."


def _deg(size):
    thick = max(1, int(size * 0.075 + 0.5))
    return max(1.5, size * 0.1), thick


def degree(x, cy, size, pen=None):
    """A degree ring for text of this size, drawn right of x. Returns its right edge."""
    r, thick = _deg(size)
    ring = shape.circle(x + thick / 2 + r, cy - size * 0.27, r).stroke(thick, shape.ALIGN_CENTER)
    screen.pen = pen or TEXT
    screen.shape(ring)
    return x + thick + r * 2 + 1


def put_temp(v, x, cy, size, pen=None, unit=None):
    """Writes a temperature such as 21° (and an optional unit letter) from x. Returns its right edge."""
    x = put(str(v), x, cy, size, pen)
    x = degree(x, cy, size, pen)
    if unit:
        x = put(unit, x, cy, size, pen)
    return x


def temp_width(v, size, unit=None):
    r, thick = _deg(size)
    w = text_w(str(v), size) + thick + r * 2 + 1
    if unit:
        w += text_w(unit, size)
    return w


# -------------------------------------------------------------------- shapes

def disc(x, y, r, pen):
    screen.pen = pen
    screen.shape(shape.circle(x, y, r))


def pill(x, y, w, h, pen, r=None):
    screen.pen = pen
    screen.shape(shape.rounded_rectangle(x, y, w, h, h / 2 if r is None else r))


def card(x, y, w, h, r=12, fill=None, edge=True):
    """A dark glass panel with a hairline edge."""
    screen.pen = fill or CARD
    screen.shape(shape.rounded_rectangle(x, y, w, h, r))
    if edge:
        screen.pen = CARD_EDGE
        screen.shape(shape.rounded_rectangle(x, y, w, h, r).stroke(1, shape.ALIGN_INNER))


def arc(cx, cy, ri, ro, a0, a1, pen, cap=False):
    """A ring segment from a0 to a1 degrees (0 = up, clockwise), wrapping past 360."""
    if a1 - a0 < 0.5:
        return
    screen.pen = pen
    if a1 > 360 and a0 < 360:
        screen.shape(shape.arc(cx, cy, ri, ro, a0, 360))
        screen.shape(shape.arc(cx, cy, ri, ro, 0, a1 - 360))
    elif a0 >= 360:
        screen.shape(shape.arc(cx, cy, ri, ro, a0 - 360, a1 - 360))
    else:
        screen.shape(shape.arc(cx, cy, ri, ro, a0, a1))
    if cap:
        rm = (ri + ro) / 2
        rc = (ro - ri) / 2
        for a in (a0, a1):
            a = math.radians(a)
            screen.shape(shape.circle(cx + math.sin(a) * rm, cy - math.cos(a) * rm, rc))


def gauge(cx, cy, r, frac, pen, width=5):
    """A 270 degree dial with a gap at the bottom, filled to frac (0..1)."""
    frac = 0.0 if frac < 0 else (1.0 if frac > 1 else frac)
    arc(cx, cy, r - width, r, 225, 495, TRACK, True)
    if frac > 0.01:
        arc(cx, cy, r - width, r, 225, 225 + 270 * frac, pen, True)


# --------------------------------------------------------------------- icons

def sun(cx, cy, r, t=0, small=False):
    if not small:
        disc(cx, cy, r * 1.95, SUN_GLOW_A)
        disc(cx, cy, r * 1.5, SUN_GLOW_B)
    base = t * 0.012
    rays = []
    lw = max(1.6, r * 0.17)
    for i in range(8):
        a = math.radians(base + i * 45)
        sa = math.sin(a)
        ca = math.cos(a)
        rays.append(shape.line(cx + sa * r * 1.38, cy - ca * r * 1.38, cx + sa * r * 1.8, cy - ca * r * 1.8, lw))
    screen.pen = SUN_RAY
    screen.shape(rays)
    disc(cx, cy, r, SUN_BODY)
    if not small:
        disc(cx - r * 0.22, cy - r * 0.22, r * 0.56, SUN_HI)


def moon_points(cx, cy, r, phase, tilt=0.0):
    """Outline of the lit part of the moon at a phase of 0..1 (0 new, 0.5 full)."""
    side = 1 if phase < 0.5 else -1
    k = math.cos(phase * TAU)
    ct = math.cos(tilt)
    st = math.sin(tilt)
    pts = []
    n = 14
    for i in range(n + 1):
        th = math.pi * i / n
        x = side * r * math.sin(th)
        y = -r * math.cos(th)
        pts.append(vec2(cx + x * ct - y * st, cy + x * st + y * ct))
    for i in range(n + 1):
        th = math.pi - math.pi * i / n
        x = side * k * r * math.sin(th)
        y = -r * math.cos(th)
        pts.append(vec2(cx + x * ct - y * st, cy + x * st + y * ct))
    return pts


def moon(cx, cy, r, phase=0.2, tilt=-0.5, glow=True):
    if glow:
        disc(cx, cy, r * 1.7, rgb(0xFFFFE0, 20))
        disc(cx, cy, r * 1.3, rgb(0xFFFFE0, 28))
    screen.pen = MOON
    screen.shape(shape.custom(moon_points(cx, cy, r, phase, tilt)))


def cloud(cx, cy, w, pen, shade=None):
    """A cloud w wide and 0.62 w tall, centred on cx, cy."""

    def parts(dy):
        return [
            shape.circle(cx + 0.02 * w, cy - 0.06 * w + dy, 0.25 * w),
            shape.circle(cx - 0.22 * w, cy + 0.02 * w + dy, 0.19 * w),
            shape.circle(cx + 0.27 * w, cy + 0.08 * w + dy, 0.15 * w),
            shape.rounded_rectangle(cx - 0.46 * w, cy + 0.06 * w + dy, 0.92 * w, 0.25 * w, 0.125 * w),
        ]

    if shade is not None:
        screen.pen = shade
        screen.shape(parts(0.03 * w))
    screen.pen = pen
    screen.shape(parts(0))


def _phase(t, i, n, period):
    if t:
        return ((t / period) + i / n) % 1.0
    return (i * 0.37 + 0.1) % 0.8


def rain_drops(cx, y0, w, n, t, length, width, pen_rgb):
    for i in range(n):
        ph = _phase(t, i, n, 850.0)
        x = cx - w / 2 + w * (i + 0.5) / n - ph * length * 0.5
        y = y0 + ph * length * 2.4
        a = int(255 * min(1.0, (1 - ph) * 2.2))
        screen.pen = color.rgb(pen_rgb[0], pen_rgb[1], pen_rgb[2], a)
        screen.shape(shape.line(x, y, x - length * 0.3, y + length, width))


def snow_flakes(cx, y0, w, n, t, r):
    for i in range(n):
        ph = _phase(t, i, n, 2200.0)
        x = cx - w / 2 + w * (i + 0.5) / n + math.sin(ph * TAU * 1.5 + i) * r * 1.6
        y = y0 + ph * r * 9
        a = int(255 * min(1.0, (1 - ph) * 2.2))
        screen.pen = color.rgb(255, 255, 255, a)
        screen.shape(shape.circle(x, y, r))


_BOLT = ((0.55, 0), (0.0, 0.95), (0.42, 0.95), (0.2, 1.9), (0.95, 0.7), (0.5, 0.7), (0.8, 0))


def bolt(cx, y0, h, t):
    k = h / 1.9
    ox = cx - 0.475 * k
    screen.pen = BOLT if (not t or (t // 260) % 6) else rgb(0xFFFFFF)
    screen.shape(shape.custom([vec2(ox + x * k, y0 + y * k) for x, y in _BOLT]))


def icon(kind, day, cx, cy, s, t=0):
    """A weather glyph about s px wide, centred on cx, cy. t is badge.ticks (0 holds it still)."""
    small = s < 40
    shade = None if small else CLOUD_SHADE

    if kind == td.CLEAR:
        if day:
            sun(cx, cy, s * 0.27, t, small)
        else:
            moon(cx, cy, s * 0.31, 0.2, -0.5, not small)
            if not small:
                for dx, dy, p in ((0.38, -0.3, 0), (0.3, 0.26, 1.7), (-0.4, 0.2, 3.1)):
                    a = 0.5 + 0.5 * math.sin(t / 420.0 + p) if t else 0.8
                    disc(cx + dx * s, cy + dy * s, s * 0.022, color.rgb(255, 255, 255, int(110 + 140 * a)))

    elif kind == td.PARTLY:
        if day:
            sun(cx - s * 0.16, cy - s * 0.15, s * 0.2, t, small)
        else:
            moon(cx - s * 0.15, cy - s * 0.14, s * 0.22, 0.2, -0.5, not small)
        cloud(cx + s * 0.08, cy + s * 0.1, s * 0.78, CLOUD, shade)

    elif kind == td.CLOUDY:
        cloud(cx - s * 0.17, cy - s * 0.13, s * 0.55, CLOUD_BACK)
        cloud(cx + s * 0.04, cy + s * 0.07, s * 0.82, CLOUD, shade)

    elif kind == td.FOG:
        cloud(cx, cy - s * 0.2, s * 0.7, CLOUD, shade)
        for i, w in enumerate((0.72, 0.52, 0.64)):
            drift = math.sin(t / 900.0 + i * 1.7) * s * 0.05 if t else 0
            pill(cx - s * w / 2 + drift, cy + s * (0.08 + i * 0.13), s * w, max(2.0, s * 0.065), rgb(0xFFFFFF, 215))

    elif kind == td.DRIZZLE or kind == td.RAIN:
        cloud(cx, cy - s * 0.15, s * 0.8, STORM_CLOUD if kind == td.RAIN else CLOUD_BACK, None if small else STORM_SHADE)
        n = 4 if kind == td.RAIN else 3
        length = s * (0.14 if kind == td.RAIN else 0.09)
        rain_drops(cx, cy + s * 0.2, s * 0.56, n, t, length, max(1.4, s * (0.035 if kind == td.RAIN else 0.025)),
                   (0x7C, 0xC4, 0xFF))

    elif kind == td.SNOW:
        cloud(cx, cy - s * 0.15, s * 0.8, CLOUD_BACK, None if small else STORM_SHADE)
        snow_flakes(cx, cy + s * 0.2, s * 0.56, 4, t, max(1.3, s * 0.035))

    else:  # storm
        cloud(cx, cy - s * 0.17, s * 0.8, STORM_CLOUD, None if small else STORM_SHADE)
        bolt(cx + s * 0.02, cy + s * 0.08, s * 0.36, t)


# -------------------------------------------------------------------- scenery

class Scene:
    """Gradient sky, glow, stars (pre-rendered) plus drifting clouds, rain, snow, fog."""

    def __init__(self):
        self.bg = image(W, H)
        self.bg.antialias = image.X4
        self.key = None
        self.kind = td.CLEAR
        self.day = True
        self.clouds = []
        self.parts = []
        self.twinkle = []

    def set(self, kind, day):
        key = (kind, day)
        if key == self.key:
            return
        self.key = key
        self.kind = kind
        self.day = day
        top, bot = theme(kind, day)
        bg = self.bg
        bg.pen = brush.gradient(brush.LINEAR, 0, 0, 0, H, [(0, rgb(top)), (1, rgb(bot))])
        bg.clear()

        if day and kind in (td.CLEAR, td.PARTLY):
            glow = 120 if kind == td.CLEAR else 70
            bg.pen = brush.gradient(brush.RADIAL, 262, 34, 262 + 190, 34, [
                (0.0, rgb(0xFFFFFF, glow)),
                (0.3, rgb(0xFFF1C8, glow // 2)),
                (1.0, rgb(0xFFFFFF, 0)),
            ])
            bg.shape(shape.circle(262, 34, 190))

        self.twinkle = []
        if not day and kind in (td.CLEAR, td.PARTLY, td.CLOUDY):
            n = 46 if kind == td.CLEAR else 22
            seed = 7
            for i in range(n):
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                x = (seed >> 8) % W
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                y = (seed >> 8) % 150
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                r = 0.6 + ((seed >> 8) % 6) / 6.0
                bg.pen = rgb(0xFFFFFF, 90 + (seed >> 12) % 140)
                bg.shape(shape.circle(x, y, r))
                if i % 6 == 0:
                    self.twinkle.append((x, y, i))

        try:
            bg.vignette(70)
        except (AttributeError, ValueError):
            pass

        self._make_clouds(kind, day, top, bot)
        self._make_particles(kind)

    def _make_clouds(self, kind, day, top, bot):
        specs = {
            td.CLEAR: 1 if day else 0, td.PARTLY: 3, td.CLOUDY: 5, td.DRIZZLE: 4,
            td.RAIN: 4, td.SNOW: 3, td.STORM: 4, td.FOG: 0,
        }
        n = specs.get(kind, 2)
        dark = kind == td.STORM or (kind in (td.RAIN, td.DRIZZLE) and not day)
        tint = 0x14122A if kind == td.STORM else 0xFFFFFF
        amount = 0.22 if kind == td.STORM else (0.15 if day else 0.07)
        self.clouds = []
        seed = 11
        for i in range(n):
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            y = 40 + (seed >> 8) % 120
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            w = 70 + (seed >> 8) % 70
            seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
            x = (seed >> 8) % (W + 2 * w)
            sky = _mix_int(top, bot, y / H)
            amt = amount if not dark else 0.14
            self.clouds.append((x, y, w, 4 + (i * 3) % 7, rgb(_mix_int(sky, tint, amt))))

    def _make_particles(self, kind):
        self.parts = []
        if kind in (td.RAIN, td.DRIZZLE, td.STORM):
            n = {td.RAIN: 26, td.DRIZZLE: 14, td.STORM: 34}[kind]
            seed = 3
            for i in range(n):
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                x = (seed >> 8) % (W + 60)
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                y = (seed >> 8) % H
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                v = 1.0 + ((seed >> 8) % 100) / 100.0
                self.parts.append((x, y, v))
        elif kind == td.SNOW:
            seed = 5
            for i in range(30):
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                x = (seed >> 8) % W
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                y = (seed >> 8) % H
                seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
                v = 0.6 + ((seed >> 8) % 100) / 160.0
                self.parts.append((x, y, v))

    def draw(self, t):
        kind = self.kind
        screen.blit(self.bg, 0, 0)

        for x, y, tw in self.twinkle:
            a = 0.5 + 0.5 * math.sin(t / 500.0 + tw)
            screen.pen = color.rgb(255, 255, 255, int(40 + 200 * a))
            screen.rectangle(x - 1, y, 3, 1)
            screen.rectangle(x, y - 1, 1, 3)

        for x, y, w, speed, pen in self.clouds:
            px = (x + speed * t / 1000.0) % (W + 2 * w) - w
            cloud(px, y, w, pen)

        if kind == td.FOG:
            screen.pen = rgb(0xFFFFFF, 34)
            for i in range(3):
                x = -60 + math.sin(t / 3200.0 + i * 2.1) * 50
                screen.shape(shape.rounded_rectangle(x, 62 + i * 52, 260, 26, 13))
                screen.shape(shape.rounded_rectangle(W - 200 - x * 0.6, 84 + i * 52, 230, 22, 11))

        elif self.parts:
            if kind == td.SNOW:
                screen.pen = rgb(0xFFFFFF, 190)
                for x, y, v in self.parts:
                    py = (y + 22 * v * t / 1000.0) % (H + 8) - 4
                    px = x + math.sin(t / 900.0 + y) * 6
                    screen.circle(int(px), int(py), 1 if v < 0.9 else 2)
            else:
                heavy = kind == td.STORM
                screen.pen = rgb(0xC8DCFF, 120 if not heavy else 150)
                ln = 8 if kind == td.RAIN else (5 if kind == td.DRIZZLE else 11)
                speed = {td.RAIN: 260, td.DRIZZLE: 150, td.STORM: 380}[kind]
                for x, y, v in self.parts:
                    py = (y + speed * v * t / 1000.0) % (H + 20) - 10
                    px = (x - py * 0.25) % (W + 20) - 10
                    screen.line(int(px), int(py), int(px - ln * 0.25), int(py + ln))

        if kind == td.STORM:
            m = t % 7000
            if m < 90 or 180 < m < 240:
                screen.pen = rgb(0xFFFFFF, 60)
                screen.rectangle(0, 0, W, H)
