import builtins
import unittest
from unittest import mock

import support
import fixtures

support.install_firmware()
import tc_art as art  # noqa: E402 - needs the fake firmware globals installed above
import tc_coffee  # noqa: E402
import tc_data as td  # noqa: E402
import tc_pages as pg  # noqa: E402


def weather(current=None, hourly=None, daily=None):
    return td.Weather(fixtures.forecast(current, hourly, daily), fixtures.PLACE)


class ArtHelperTests(unittest.TestCase):
    def test_ease_is_clamped_and_monotonic(self):
        self.assertEqual(art.ease(-1), 0.0)
        self.assertEqual(art.ease(0), 0.0)
        self.assertEqual(art.ease(1), 1.0)
        self.assertEqual(art.ease(5), 1.0)
        steps = [art.ease(i / 20.0) for i in range(21)]
        self.assertEqual(steps, sorted(steps))
        self.assertGreater(art.ease(0.5), 0.5)  # ease-out starts fast

    def test_lerp(self):
        self.assertEqual(art.lerp(10, 20, 0), 10)
        self.assertEqual(art.lerp(10, 20, 1), 20)
        self.assertEqual(art.lerp(10, 20, 0.25), 12.5)

    def test_mix_int_blends_each_channel(self):
        self.assertEqual(art._mix_int(0x000000, 0xFFFFFF, 0), 0x000000)
        self.assertEqual(art._mix_int(0x000000, 0xFFFFFF, 1), 0xFFFFFF)
        self.assertEqual(art._mix_int(0xFF0000, 0x0000FF, 0.5), 0x7F007F)

    def test_every_kind_has_a_day_and_night_theme(self):
        for kind in range(8):
            for day in (True, False):
                top, bottom = art.theme(kind, day)
                self.assertTrue(0 <= top <= 0xFFFFFF and 0 <= bottom <= 0xFFFFFF)

    def test_unknown_kind_gets_the_cloudy_theme(self):
        self.assertEqual(art.theme(99, True), art.theme(td.CLOUDY, True))

    def test_fit_shortens_with_an_ellipsis(self):
        measure = lambda s: art.text_w(s, 10)
        self.assertEqual(art.fit("Short", 10, 200), "Short")
        fitted = art.fit("A very long place name indeed", 10, 80)
        self.assertTrue(fitted.endswith("..."))
        self.assertLessEqual(measure(fitted), 80)
        self.assertGreater(len(fitted), 3)

    def test_fit_never_loops_forever_on_a_tiny_width(self):
        self.assertEqual(art.fit("Anything", 10, 1), "A...")


class FormatHelperTests(unittest.TestCase):
    def test_hhmm_24_hour(self):
        self.assertEqual(pg.hhmm(0, True), "00:00")
        self.assertEqual(pg.hhmm(7 * 60 + 58, True), "07:58")
        self.assertEqual(pg.hhmm(1440 + 5, True), "00:05")

    def test_hhmm_12_hour(self):
        self.assertEqual(pg.hhmm(0, False), "12:00a")
        self.assertEqual(pg.hhmm(12 * 60, False), "12:00p")
        self.assertEqual(pg.hhmm(15 * 60 + 53, False), "3:53p")

    def test_hhmm_without_a_time(self):
        self.assertEqual(pg.hhmm(None, True), "--:--")

    def test_wrap_breaks_on_words(self):
        lines = pg.wrap("one two three four five six", 10, 60, max_lines=5)  # about 10 characters per line
        self.assertGreater(len(lines), 1)
        self.assertEqual(" ".join(lines), "one two three four five six")

    def test_wrap_truncates_long_text(self):
        lines = pg.wrap("word " * 40, 10, 60, max_lines=2)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("..."))

    def test_wrap_keeps_an_oversized_word_whole(self):
        self.assertEqual(pg.wrap("Supercalifragilisticexpialidocious", 10, 40), ["Supercalifragilisticexpialidocious"])

    def test_notes_fade_in_and_out(self):
        self.assertEqual(pg._fades(-5), (1.0, 0.0))
        self.assertEqual(pg._fades(pg.NOTE_MS), (1.0, 0.0))  # over: hints are back
        self.assertEqual(pg._fades(0), (1.0, 0.0))  # the hints start fully visible
        hints, note = pg._fades(pg.NOTE_MS / 2)
        self.assertEqual((hints, note), (0.0, 1.0))
        for age in range(0, pg.NOTE_MS, 25):
            hints, note = pg._fades(age)
            self.assertTrue(0.0 <= hints <= 1.0 and 0.0 <= note <= 1.0, age)


class ModesTests(unittest.TestCase):
    def test_counts_per_page(self):
        self.assertEqual([pg.modes(p, weather()) for p in range(len(pg.PAGES))], [2, 2, 8, 7, 7, 4])

    def test_week_and_sun_follow_the_number_of_days(self):
        wx = weather()
        wx.d_max = wx.d_max[:5]
        self.assertEqual(pg.modes(2, wx), 6)
        self.assertEqual(pg.modes(4, wx), 5)

    def test_one_name_per_page(self):
        self.assertEqual(len(pg.PAGE_NAMES), len(pg.PAGES))


def _render_all(testcase, wx, imp=False, h24=True):
    """Draws every page in every view at the start, middle and end of its animation."""
    ctx = pg.Ctx()
    ctx.wx = wx
    ctx.imp = imp
    ctx.h24 = h24
    ctx.source = "IP address"
    ctx.updated = "Just now"
    ctx.battery = 64
    ctx.ssid = "HomeWifi"
    drawn = 0
    for page in range(len(pg.PAGES)):
        for sub in range(pg.modes(page, wx)):
            for e in (0.0, 0.5, 1.0):
                ctx.sub, ctx.e, ctx.se, ctx.t = sub, e, e, 1234
                builtins.screen.reset_mock()
                try:
                    pg.PAGES[page](ctx)
                except Exception as err:  # noqa: BLE001
                    testcase.fail("page %d view %d e=%.1f raised %r" % (page, sub, e, err))
                drawn += builtins.screen.shape.call_count + builtins.screen.text.call_count
    testcase.assertGreater(drawn, 0)


class RenderSmokeTests(unittest.TestCase):
    """The drawing code runs against a recording fake screen: a crash (bad index, bad
    arithmetic, missing key) in any screen or view fails here instead of on the badge."""

    def test_default_forecast(self):
        _render_all(self, weather())

    def test_imperial_and_twelve_hour_clock(self):
        _render_all(self, weather(), imp=True, h24=False)

    def test_daytime(self):
        _render_all(self, weather(current={"is_day": 1}))

    def test_stormy_week(self):
        codes = [95] * 24
        _render_all(self, weather(
            current={"weather_code": 95, "wind_speed_10m": 80, "wind_gusts_10m": 110, "uv_index": 12},
            hourly={"weather_code": codes, "precipitation_probability": [100] * 24, "uv_index": [11.5] * 24},
            daily={"weather_code": [95] * 7, "precipitation_probability_max": [100] * 7},
        ))

    def test_extreme_cold_and_snow(self):
        _render_all(self, weather(
            current={"temperature_2m": -35, "apparent_temperature": -45, "weather_code": 75},
            hourly={"temperature_2m": [-35.0] * 24, "weather_code": [75] * 24},
            daily={"temperature_2m_max": [-30.0] * 7, "temperature_2m_min": [-40.0] * 7, "weather_code": [75] * 7},
        ))

    def test_flat_series_do_not_divide_by_zero(self):
        _render_all(self, weather(hourly={"temperature_2m": [15.0] * 24, "pressure_msl": [1013.0] * 24}))

    def test_missing_sunrise_and_sunset(self):
        _render_all(self, weather(daily={"sunrise": [None] * 7, "sunset": [None] * 7}))

    def test_missing_values_everywhere(self):
        _render_all(self, weather(
            current={"wind_gusts_10m": None, "uv_index": None, "precipitation": None},
            hourly={"precipitation_probability": [None] * 24},
            daily={"precipitation_probability_max": [None] * 7, "precipitation_sum": [None] * 7},
        ))

    def test_saved_copy_from_an_older_version(self):
        raw = fixtures.without(
            fixtures.forecast(),
            "wind_speed_10m", "relative_humidity_2m", "pressure_msl", "cloud_cover", "uv_index",
            daily_keys=("wind_speed_10m_max",),
        )
        _render_all(self, td.Weather(raw, fixtures.PLACE))

    def test_long_place_name_and_no_region(self):
        place = dict(fixtures.PLACE, name="Llanfairpwllgwyngyllgogerychwyrndrobwllllantysiliogogogoch", region="", cc="")
        _render_all(self, td.Weather(fixtures.forecast(), place))

    def test_every_weather_kind_has_an_icon_and_a_scene(self):
        scene = art.Scene()
        for kind in range(8):
            for day in (True, False):
                scene.set(kind, day)
                scene.draw(5000)
                art.icon(kind, day, 100, 100, 110, 5000)
                art.icon(kind, day, 100, 100, 24, 0)


class ChromeSmokeTests(unittest.TestCase):
    def test_lights_menu_shows_state_and_contextual_button_hint(self):
        ctx = pg.Ctx()
        ctx.wx = weather()
        ctx.sub = 1
        for enabled, expected in ((True, "Press A to turn off"), (False, "Press A to turn on")):
            ctx.weather_lights = enabled
            builtins.screen.text.reset_mock()
            pg.page_info(ctx)
            self.assertIn(expected, [call.args[0] for call in builtins.screen.text.call_args_list])
        with mock.patch.object(pg, "put") as put:
            pg.hints(False, False, False, None, 1000, lights=True)
        self.assertIn("Toggle", [call.args[0] for call in put.call_args_list])

    def test_location_extra_views_show_which_one_up_has_selected(self):
        ctx = pg.Ctx()
        ctx.wx = weather()
        for sub in range(pg.LOCATION_VIEWS):
            with self.subTest(sub=sub), mock.patch.object(pg, "pips") as pips:
                ctx.sub = sub
                pg.page_info(ctx)
            if sub == 0:
                pips.assert_not_called()  # the place itself is the main view, as the Details tiles are
                continue
            pips.assert_called_once()
            cx, _, count, index = pips.call_args.args
            self.assertEqual((count, index), (pg.LOCATION_VIEWS - 1, sub - 1))
            row_right = cx + (count - 1) * 9 / 2.0 + 4  # the default gap, and half of the wide marker
            limit = pg.BX1 - pg.QR_SIDE if sub == 3 else pg.BX1  # on the coffee view the code takes the right side
            self.assertLess(row_right, limit)

    def test_header_fits_wifi_battery_and_percentage_with_and_without_a_clock(self):
        for clock, level, signal in (("19:05", 80, 2), (None, 0, 0), ("12:05 PM", 100, 3)):
            with self.subTest(clock=clock, level=level), mock.patch.object(pg, "wifi_glyph") as wifi, \
                    mock.patch.object(pg, "battery_glyph") as battery:
                builtins.screen.text.reset_mock()
                pg.header("A" * 80, clock, level, signal)
                texts = builtins.screen.text.call_args_list
                pct, px, _, size = next(c.args for c in texts if c.args[0].endswith("%"))
                self.assertEqual(pct, "%d%%" % level)
                wifi_x, _, bars = wifi.call_args.args
                battery_x, _, battery_level = battery.call_args.args
                self.assertEqual((bars, battery_level), (signal, level))
                city, city_x, _, city_size = texts[-1].args
                self.assertLess(city_x + art.text_w(city, city_size), wifi_x - 8)
                self.assertLess(wifi_x + 8, battery_x)
                self.assertLess(battery_x + 22, px)
                right = px + art.text_w(pct, size)
                if clock:
                    self.assertLess(right, texts[0].args[1])
                else:
                    self.assertAlmostEqual(right, pg.BX1)

    def test_wifi_glyph_lights_only_the_connected_bars(self):
        for bars in (0, 1, 2, 3):
            with mock.patch.object(pg, "arc") as arc, mock.patch.object(pg, "disc") as dot:
                pg.wifi_glyph(200, 15, bars)
            self.assertEqual([c.args[-1] for c in arc.call_args_list], [pg.TEXT] * bars + [pg.FAINT] * (3 - bars))
            self.assertIs(dot.call_args.args[-1], pg.TEXT if bars else pg.FAINT)

    def test_page_dots_for_every_page(self):
        for index in range(6):
            pg.dots(index, 6, False)
            pg.dots(index, 6, True)

    def test_page_dots_marker_moves_down_with_the_page_and_up_arrow_lights_when_deeper(self):
        def marker_y(index):
            builtins.shape.rounded_rectangle.reset_mock()
            pg.dots(index, 6)
            return builtins.shape.rounded_rectangle.call_args.args[1]

        ys = [marker_y(i) for i in range(6)]
        self.assertEqual(ys, sorted(ys))  # the first page is at the top: DOWN (next page) moves the marker down
        self.assertEqual(ys[1] - ys[0], 14)

        with mock.patch.object(pg, "_tri") as tri:
            pg.dots(0, 6, False)
            pg.dots(0, 6, True)
        top_idle, bottom_idle, top_deeper, bottom_deeper = [c.args for c in tri.call_args_list]
        self.assertEqual([a[2] for a in (top_idle, bottom_idle, top_deeper, bottom_deeper)], [True, False, True, False])
        self.assertLess(top_idle[3], top_deeper[3])  # the up arrow brightens only once a view is selected
        self.assertEqual(bottom_idle[3], bottom_deeper[3])  # the down arrow never changes
        self.assertLess(top_idle[1], bottom_idle[1])  # and it sits above the markers

    def test_hints_and_notes_at_every_stage(self):
        for age in (0, 100, 500, 1600, 3000, 3190, 5000):
            pg.hints(False, False, False, "London", 1000, "Weather updated", age)
        pg.hints(True, True, False, None, 1000)
        pg.hints(False, False, True, "New York", 1000)

    def test_splash_and_failure(self):
        pg.splash("Connecting to Wi-Fi...", 1000)
        pg.failure("Can't get the weather", "Network problem (-202) " * 6, 1000)
        with mock.patch.object(pg, "put_c") as put_c:
            pg.failure("Can't get the weather", "Wi-Fi network not found", 1000, "Press B to view offline")
        self.assertTrue(any(call.args[0] == "Press B to view offline" for call in put_c.call_args_list))


def _module(rows, size, r, c):
    return rows[r] >> (size - 1 - c) & 1


# Alignment pattern centres for the small QR versions (2 to 6) a short link needs.
_ALIGN = {2: (6, 18), 3: (6, 22), 4: (6, 26), 5: (6, 30), 6: (6, 34)}
_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: r * c % 2 + r * c % 3 == 0,
    lambda r, c: (r * c % 2 + r * c % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + r * c % 3) % 2 == 0,
)


def _format_info(rows, size):
    """The 15 format bits, read from both places the standard repeats them."""
    first = [(i, 8) if i < 6 else (i + 1, 8) if i < 8 else (size - 15 + i, 8) for i in range(15)]
    second = [(8, size - 1 - i) if i < 8 else (8, 7) if i == 8 else (8, 14 - i) for i in range(15)]
    return [sum(_module(rows, size, r, c) << i for i, (r, c) in enumerate(spots)) for spots in (first, second)]


def _format_bits(data):
    """The 15 format bits for 5 data bits: a BCH remainder, then the standard's XOR mask."""
    rest = data << 10
    while rest.bit_length() > 10:
        rest ^= 0x537 << (rest.bit_length() - 11)
    return (data << 10 | rest) ^ 0x5412


def _is_function(size, r, c):
    """True for modules that hold no data: finders, format info, timing, alignment."""
    if (r < 9 and c < 9) or (r < 9 and c >= size - 8) or (r >= size - 8 and c < 9) or r == 6 or c == 6:
        return True
    centres = _ALIGN[(size - 17) // 4]
    corners = ((6, 6), (6, centres[-1]), (centres[-1], 6))
    return any(abs(r - ar) <= 2 and abs(c - ac) <= 2 for ar in centres for ac in centres if (ar, ac) not in corners)


def _decode(rows, size):
    """Reads the text of a byte-mode QR matrix, the way a scanner would."""
    mask = _MASKS[(_format_info(rows, size)[0] ^ 0x5412) >> 10 & 7]
    bits = []
    col, up = size - 1, True
    while col > 0:
        if col == 6:
            col -= 1
        for step in range(size):
            r = size - 1 - step if up else step
            for c in (col, col - 1):
                if not _is_function(size, r, c):
                    bits.append(_module(rows, size, r, c) ^ int(mask(r, c)))
        up = not up
        col -= 2
    pos = 0

    def take(n):
        nonlocal pos
        value = 0
        for bit in bits[pos:pos + n]:
            value = value << 1 | bit
        pos += n
        return value

    assert take(4) == 0b0100, "not byte mode"
    return bytes(take(8) for _ in range(take(8))).decode()


class CoffeeCodeTests(unittest.TestCase):
    """The stored QR code is checked without a scanner: structure, format bits, and the
    text it carries, so the link on screen and the code can't drift apart."""

    rows = tc_coffee.ROWS
    size = tc_coffee.SIZE

    def test_shape(self):
        self.assertEqual(len(self.rows), self.size)
        self.assertEqual((self.size - 17) % 4, 0)
        self.assertTrue(all(0 <= row < 1 << self.size for row in self.rows))

    def test_finders_timing_and_dark_module(self):
        n = self.size
        for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
            for dy in range(7):
                for dx in range(7):
                    ring = max(abs(dy - 3), abs(dx - 3))
                    self.assertEqual(_module(self.rows, n, r0 + dy, c0 + dx), 0 if ring == 2 else 1)
        for i in range(8, n - 8):
            self.assertEqual(_module(self.rows, n, 6, i), 1 - i % 2)
            self.assertEqual(_module(self.rows, n, i, 6), 1 - i % 2)
        self.assertEqual(_module(self.rows, n, n - 8, 8), 1)

    def test_format_information_is_valid_and_repeated(self):
        first, second = _format_info(self.rows, self.size)
        self.assertEqual(first, second)
        data = (first ^ 0x5412) >> 10
        self.assertEqual(_format_bits(data), first)
        self.assertEqual(data >> 3, 0b00)  # error correction level M

    def test_the_code_carries_the_link_shown_on_screen(self):
        self.assertEqual(_decode(self.rows, self.size), tc_coffee.URL)

    def test_a_flipped_module_would_be_caught(self):
        rows = list(self.rows)
        rows[self.size - 3] ^= 1 << 5  # inside the data area
        self.assertNotEqual(_decode(rows, self.size), tc_coffee.URL)

    def test_runs_of_a_small_pattern(self):
        self.assertEqual(pg.qr_runs((0b101, 0b000, 0b111), 3), [(0, 0, 1), (2, 0, 1), (0, 2, 3)])

    def test_runs_rebuild_the_matrix_with_no_touching_neighbours(self):
        runs = pg.qr_runs(self.rows, self.size)
        rebuilt = [0] * self.size
        for col, row, n in runs:
            for x in range(col, col + n):
                rebuilt[row] |= 1 << (self.size - 1 - x)
        self.assertEqual(rebuilt, list(self.rows))
        ends = {(col + n, row) for col, row, n in runs}
        self.assertFalse(any((col, row) in ends for col, row, _n in runs), "adjacent runs were not merged")


class CoffeeViewTests(unittest.TestCase):
    def draw(self):
        ctx = pg.Ctx()
        ctx.wx = weather()
        ctx.sub = 3
        ctx.source = "IP address"
        ctx.updated = "Just now"
        builtins.screen.reset_mock()
        pg.PAGES[5](ctx)

    def test_the_logo_is_loaded_once_and_drawn_on_the_screen(self):
        saved = list(pg._logo)
        pg._logo.clear()
        builtins.image.load.reset_mock()
        try:
            self.draw()
            self.draw()
            builtins.image.load.assert_called_once_with("bmc-logo.png")
            self.assertEqual(builtins.screen.blit.call_count, 1)
        finally:
            pg._logo[:] = saved

    def test_the_view_still_draws_when_the_logo_file_is_missing(self):
        saved = list(pg._logo)
        pg._logo.clear()
        builtins.image.load.reset_mock()
        builtins.image.load.side_effect = OSError
        try:
            self.draw()
            self.draw()
            self.assertEqual(builtins.image.load.call_count, 1)  # a missing file is not retried every frame
            builtins.screen.blit.assert_not_called()
            self.assertGreater(builtins.screen.rectangle.call_count, 50)  # the QR code is still there
        finally:
            builtins.image.load.side_effect = None
            pg._logo[:] = saved


if __name__ == "__main__":
    unittest.main()
