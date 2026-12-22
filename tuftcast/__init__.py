"""tuftcast: a weather station for the Badgeware Tufty 2350.

DOWN  next screen (hold for the previous one)
UP    more on this screen: each screen has extra views to step through
A     units (C / F)      B  refresh      C  next place
HOME  back to the menu

Settings live in config.py. Location comes from your IP address, the forecast
from Open-Meteo.
"""

try:
    badge
except NameError:
    # The firmware the badge ships with (v1) has no `badge`; v2 and later do
    raise RuntimeError("Needs Badgeware firmware v3.0 or newer. Update it: github.com/pimoroni/tufty2350/releases")

import gc
import math

import config
import tc_art as art
import tc_data as td
import tc_lights
import tc_net
import tc_pages as pg

try:
    import secrets

    SSID = getattr(secrets, "WIFI_SSID", "")
except ImportError:
    SSID = ""

badge.mode(HIRES | VSYNC)
screen.antialias = image.X4
screen.font = font.load("/system/assets/fonts/MonaSans-Medium.af")

N_PAGES = len(pg.PAGES)
PLACES = [p for p in getattr(config, "PLACES", []) if p]
REFRESH_MS = int(getattr(config, "REFRESH_MINUTES", 30) * 60 * 1000)
H24 = getattr(config, "CLOCK_24H", True)
ENTER_MS = 650
SUB_MS = 420
SLIDE_MS = 260
SLIDE_PX = 14
HOLD_MS = 450
RETRY_MS = 120000
SIGNAL_MS = 2000
LIGHT_PERIOD_MS = 2200
LIGHT_FADE_MS = 500
LIGHT_PEAK = 0.28

store = {"units": None, "loc": 0, "auto": None, "geo": {}, "raw": None, "place": None, "raw_loc": 0, "hint": True,
         "weather_lights": True}
# Keep the legacy key so an app rename does not discard saved settings or forecast data.
STATE_KEY = "tufycast"
State.load(STATE_KEY, store)


def save():
    State.save(STATE_KEY, store)


def imperial():
    return (store["units"] or getattr(config, "UNITS", "metric")) == "imperial"


class App:
    def __init__(self):
        self.scene = art.Scene()
        self.ctx = pg.Ctx()
        self.page = 0
        self.sub = 0  # which extra view of the page UP has selected (0 = the main one)
        self.sub_t = -10000
        self.down_at = None  # when DOWN went down, until it is released or counts as a hold
        self.wx = None
        self.fetched = 0
        self.stale = False  # showing a saved copy until a fresh forecast arrives
        self.failed = False
        self.offline = False
        self.manual = False
        self.job = None
        self.start_at = None
        self.retry_at = 0
        self.status = "Starting..."
        self.error = None
        self.toast_msg = ""
        self.toast_at = -10000
        self.enter_t = badge.ticks
        self.want = None
        self.anim = None
        self.snap_a = None
        self.snap_b = None
        self.snaps = None  # None = not tried yet, then True / False
        self.battery = 100
        self.battery_at = -10000
        self.signal = 0
        self.signal_at = -SIGNAL_MS
        self.light = tc_lights.OFF
        self.light_mode = None
        self.light_at = badge.ticks
        self.light_from = tc_lights.OFF
        self.loc = store["loc"] if 0 <= store["loc"] <= len(PLACES) else 0

        self.scene.set(td.PARTLY, True)
        raw, place = store["raw"], store["place"]
        if raw and place and store["raw_loc"] == self.loc:
            try:
                self.show(raw, place, True)
            except Exception:  # noqa: BLE001 - ignore a damaged cache
                self.wx = None
        self.start_at = badge.ticks

    # ----------------------------------------------------------------- data

    def show(self, raw, place, stale):
        wx = td.Weather(raw, place)
        self.wx = wx
        self.stale = stale
        self.fetched = badge.ticks
        self.scene.set(wx.kind, wx.is_day)

    def fetch(self, loc):
        yield from tc_net.connect()
        if loc == 0:
            self.status = "Finding your location..."
            try:
                place = yield from tc_net.locate()
                store["auto"] = place
            except Exception:  # noqa: BLE001 - fall back to the last known spot
                place = store["auto"]
                if not place:
                    raise
        else:
            name = PLACES[loc - 1]
            place = store["geo"].get(name)
            if place is None:
                self.status = "Looking up %s..." % name
                place = yield from tc_net.geocode(name)
                store["geo"][name] = place
        self.status = "Fetching the forecast..."
        raw = yield from tc_net.forecast(place["lat"], place["lon"])
        return place, raw

    def start(self, manual):
        gc.collect()
        self.manual = manual
        self.start_at = None
        self.status = "Connecting to Wi-Fi..."
        self.job = self.fetch(self.loc)

    def cancel(self):
        if self.job is not None:
            try:
                self.job.close()
            except Exception:  # noqa: BLE001
                pass
        self.job = None
        self.start_at = None

    def step(self, t):
        if self.job is None:
            if self.start_at is not None and t >= self.start_at:
                self.start(False)
            elif REFRESH_MS > 0 and self.wx is not None and not self.stale and not self.failed and t - self.fetched >= REFRESH_MS:
                self.start(False)
            elif self.failed and t >= self.retry_at:
                self.start(False)
            return
        try:
            next(self.job)
        except StopIteration as e:
            self.job = None
            try:
                self.done(e.value[0], e.value[1], t)
            except Exception as err:  # noqa: BLE001
                self.fail(err, t)
        except Exception as err:  # noqa: BLE001
            self.job = None
            self.fail(err, t)

    def done(self, place, raw, t):
        first = self.wx is None
        self.show(raw, place, False)  # parse before caching, so a bad reply never reaches the saved copy
        store["raw"] = raw
        store["place"] = place
        store["raw_loc"] = self.loc
        self.failed = False
        self.offline = False
        self.error = None
        if first:
            self.enter_t = t
        if self.manual:
            self.say("Weather updated", t)
        elif store["hint"]:
            self.say("DOWN: next screen, UP: more", t)
        store["hint"] = False
        save()
        gc.collect()

    def fail(self, err, t):
        if isinstance(err, tc_net.NetError) and err.args:
            detail = str(err.args[0])
        elif isinstance(err, OSError):
            detail = "Network problem (%s)" % err
        else:
            detail = "%s: %s" % (type(err).__name__, err)
        self.failed = True
        self.retry_at = t + RETRY_MS
        self.toast_msg = ""
        if self.wx is None or self.manual or not self.offline:
            self.error = ("Can't get the weather", detail)
        gc.collect()

    def say(self, message, t):
        self.toast_msg = message
        self.toast_at = t

    def update_lights(self, t, fetching):
        mode = "fetch" if fetching else (self.wx.kind if self.wx is not None and store["weather_lights"] else None)
        if mode != self.light_mode:
            self.light_mode = mode
            self.light_at = t
            self.light_from = self.light
        elapsed = t - self.light_at
        if fetching:
            phase = (elapsed % LIGHT_PERIOD_MS) / LIGHT_PERIOD_MS
            wave = (1 - math.cos(art.TAU * phase)) / 2
            target = (LIGHT_PEAK * wave,) * 4
        elif mode is None:
            target = tc_lights.OFF
        else:
            target = tc_lights.weather(mode, t)
        fade = (1 - math.cos(math.pi * min(1.0, elapsed / LIGHT_FADE_MS))) / 2
        level = tuple(art.lerp(self.light_from[i], target[i], fade) for i in range(4))
        if level != self.light:
            badge.caselights(*level)
            self.light = level

    # ---------------------------------------------------------------- input

    def read_buttons(self, t):
        if self.error is not None and self.wx is not None:
            if badge.pressed(BUTTON_B):
                self.error = None
                self.offline = True
                self.stale = True
                self.down_at = None
            return

        if self.wx is not None:
            # A tap on DOWN goes to the next screen; holding it goes back one.
            if badge.pressed(BUTTON_DOWN):
                self.down_at = t
            elif self.down_at is not None:
                if badge.released(BUTTON_DOWN):
                    self.down_at = None
                    self.want = 1
                elif t - self.down_at >= HOLD_MS:
                    self.down_at = None
                    self.want = -1
            if badge.pressed(BUTTON_UP) and self.anim is None and self.want is None:
                self.sub = (self.sub + 1) % pg.modes(self.page, self.wx)
                self.sub_t = t

        if badge.pressed(BUTTON_B) and self.job is None:
            self.start_at = None
            self.failed = False
            self.error = None
            self.start(True)

        if badge.pressed(BUTTON_A) and self.wx is not None:
            if self.page == 5 and self.sub == 1 and self.anim is None and self.want is None:
                store["weather_lights"] = not store["weather_lights"]
                self.say("Weather lights on" if store["weather_lights"] else "Weather lights off", t)
            else:
                store["units"] = "metric" if imperial() else "imperial"
            save()

        if badge.pressed(BUTTON_C) and PLACES:
            self.loc = (self.loc + 1) % (len(PLACES) + 1)
            store["loc"] = self.loc
            save()
            self.cancel()
            self.wx = None
            self.stale = False
            self.failed = False
            self.offline = False
            self.error = None
            self.anim = None
            self.want = None
            self.down_at = None
            self.page = 0
            self.sub = 0
            self.scene.set(td.PARTLY, True)
            self.status = "Loading %s..." % self.place_name(self.loc)
            self.start_at = t + 500

    def place_name(self, index):
        return "My location" if index == 0 else PLACES[index - 1].split(",")[0].strip()

    # -------------------------------------------------------------- drawing

    def render(self, page, e, t, sub, se):
        self.scene.draw(t)
        ctx = self.ctx
        ctx.e = e
        ctx.sub = sub
        ctx.se = se
        pg.PAGES[page](ctx)

    def begin_slide(self, t):
        d = self.want
        self.want = None
        if self.anim is not None:
            self.page = self.anim[3]
            self.anim = None
        new = (self.page + d) % N_PAGES

        if self.snaps is None:
            try:
                self.snap_a = image(art.W, art.H)
                self.snap_b = image(art.W, art.H)
                self.snaps = True
            except MemoryError:
                self.snap_a = self.snap_b = None
                self.snaps = False
        if not self.snaps:
            self.page = new
            self.sub = 0
            self.enter_t = t
            return

        self.render(self.page, 1.0, t, self.sub, 1.0)
        self.snap_a.blit(screen, vec2(0, 0))
        self.sub = 0
        self.render(new, 0.0, t, 0, 0.0)
        self.snap_b.blit(screen, vec2(0, 0))
        self.anim = (t, d, self.page, new)

    def prepare(self, t):
        ctx = self.ctx
        ctx.wx = self.wx
        ctx.imp = imperial()
        ctx.h24 = H24
        ctx.t = t
        ctx.source = "IP address" if self.loc == 0 else "Saved place"
        ctx.ssid = SSID
        ctx.battery = self.battery
        ctx.weather_lights = store["weather_lights"]
        if self.stale:
            ctx.updated = "Saved copy"
        else:
            minutes = (t - self.fetched) // 60000
            ctx.updated = "Just now" if minutes < 1 else ("%d min ago" % minutes if minutes < 90 else "%d h ago" % (minutes // 60))

    def draw(self, t):
        wx = self.wx
        if self.error is not None:
            self.scene.draw(t)
            if wx is None:
                pg.failure(self.error[0], self.error[1], t)
            else:
                pg.failure(self.error[0], self.error[1], t, "Press B to view offline")
            return
        if wx is None:
            self.scene.draw(t)
            pg.splash(self.status, t)
            return

        self.prepare(t)
        if self.sub >= pg.modes(self.page, wx):
            self.sub = 0
        if self.want is not None:
            self.begin_slide(t)

        shown = self.page
        if self.anim is not None:
            t0, d, old, new = self.anim
            p = (t - t0) / float(SLIDE_MS)
            if p >= 1:
                self.page = new
                self.anim = None
                self.enter_t = t
            else:
                # going forward, the old screen slides away upwards and the new one rises in from below
                # (the other way round when going back), like the dots' marker moving down
                q = art.ease(p)
                shown = new
                self.scene.draw(t)
                screen.blit(self.snap_a, 0, int(-d * q * SLIDE_PX))
                screen.alpha = int(255 * q)
                screen.blit(self.snap_b, 0, int(d * (1 - q) * SLIDE_PX))
                screen.alpha = 255
        if self.anim is None:
            e = art.ease((t - self.enter_t) / float(ENTER_MS))
            self.render(self.page, e, t, self.sub, min(e, art.ease((t - self.sub_t) / float(SUB_MS))))
            shown = self.page

        clock = None
        if not self.stale:
            clock = td.clock(wx.clock + (t - self.fetched) / 60000.0, H24)
        pg.header(wx.place["name"], clock, self.battery, self.signal)
        pg.dots(shown, N_PAGES, self.sub > 0)
        nxt = None
        if PLACES:
            nxt = self.place_name((self.loc + 1) % (len(PLACES) + 1))
        pg.hints(imperial(), self.job is not None or self.start_at is not None, self.failed, nxt, t,
                 self.toast_msg, t - self.toast_at, self.page == 5 and self.sub == 1 and self.anim is None)

    def update(self):
        t = badge.ticks
        if t - self.battery_at > 10000:
            self.battery_at = t
            self.battery = badge.battery_level()
        was_fetching = self.job is not None
        self.read_buttons(t)
        self.step(t)
        fetching = self.job is not None
        self.update_lights(t, fetching)
        if self.wx is not None and (t - self.signal_at >= SIGNAL_MS or (was_fetching and not fetching)):
            self.signal_at = t
            self.signal = tc_net.signal_bars()
        self.draw(t)


app = App()
run(app.update)
