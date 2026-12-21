import unittest

import support  # noqa: F401 - puts tufycast/ on sys.path
import fixtures
import tc_data as td


def cyclic_gap(a, b):
    d = abs(a - b) % 1.0
    return min(d, 1.0 - d)


def weather(current=None, hourly=None, daily=None):
    return td.Weather(fixtures.forecast(current, hourly, daily), fixtures.PLACE)


class DescribeTests(unittest.TestCase):
    def test_known_codes(self):
        self.assertEqual(td.describe(0), ("Clear sky", td.CLEAR))
        self.assertEqual(td.describe(63), ("Rain", td.RAIN))
        self.assertEqual(td.describe(73), ("Snow", td.SNOW))
        self.assertEqual(td.describe(95), ("Thunderstorm", td.STORM))

    def test_unknown_code_falls_back_to_cloudy(self):
        self.assertEqual(td.describe(999), ("Unknown", td.CLOUDY))

    def test_every_code_maps_to_a_known_kind(self):
        for code, (_, kind) in td._CODES.items():
            self.assertIn(kind, range(8), code)


class CalendarTests(unittest.TestCase):
    def test_weekday(self):
        self.assertEqual(td.weekday(2026, 12, 21), 0)  # Monday
        self.assertEqual(td.weekday(1970, 1, 1), 3)  # Thursday
        self.assertEqual(td.weekday(2000, 1, 1), 5)  # Saturday
        self.assertEqual(td.weekday(2024, 2, 29), 3)  # leap day, Thursday
        self.assertEqual(td.weekday(2026, 12, 27), 6)  # Sunday

    def test_moon_phase_at_known_new_and_full_moons(self):
        # A mean-lunation model: within about a day (0.034 of a cycle) of the real phase
        self.assertLess(cyclic_gap(td.moon_phase(2024, 1, 11), 0.0), 0.04)  # new moon
        self.assertLess(cyclic_gap(td.moon_phase(2024, 1, 25), 0.5), 0.04)  # full moon
        self.assertLess(cyclic_gap(td.moon_phase(2025, 1, 13), 0.5), 0.04)  # full moon
        self.assertLess(cyclic_gap(td.moon_phase(2025, 1, 29), 0.0), 0.04)  # new moon

    def test_moon_phase_stays_in_range(self):
        for day in range(1, 29):
            self.assertTrue(0.0 <= td.moon_phase(2026, 2, day) < 1.0)

    def test_moon_names(self):
        self.assertEqual(td.moon_name(0.0), "New moon")
        self.assertEqual(td.moon_name(0.99), "New moon")
        self.assertEqual(td.moon_name(0.13), "Waxing crescent")
        self.assertEqual(td.moon_name(0.25), "First quarter")
        self.assertEqual(td.moon_name(0.5), "Full moon")
        self.assertEqual(td.moon_name(0.75), "Last quarter")

    def test_moon_illumination(self):
        self.assertAlmostEqual(td.moon_illumination(0.0), 0.0)
        self.assertAlmostEqual(td.moon_illumination(0.25), 0.5)
        self.assertAlmostEqual(td.moon_illumination(0.5), 1.0)


class LabelTests(unittest.TestCase):
    def test_uv_label_boundaries(self):
        cases = ((0, "Low"), (2.9, "Low"), (3, "Moderate"), (5.9, "Moderate"), (6, "High"),
                 (7.9, "High"), (8, "Very high"), (10.9, "Very high"), (11, "Extreme"))
        for uv, label in cases:
            self.assertEqual(td.uv_label(uv), label, uv)

    def test_compass(self):
        cases = ((0, "N"), (11, "N"), (12, "NNE"), (90, "E"), (180, "S"), (250, "WSW"),
                 (270, "W"), (359, "N"), (360, "N"), (-90, "W"))
        for deg, name in cases:
            self.assertEqual(td.compass(deg), name, deg)


class FormatTests(unittest.TestCase):
    def test_temperature(self):
        self.assertEqual(td.temp(21.4, False), 21)
        self.assertEqual(td.temp(0, True), 32)
        self.assertEqual(td.temp(100, True), 212)
        self.assertEqual(td.temp(-40, True), -40)
        self.assertIsInstance(td.temp(20.6, False), int)

    def test_speed(self):
        self.assertEqual(td.speed(100, False), 100)
        self.assertEqual(td.speed(100, True), 62)

    def test_rain(self):
        self.assertEqual(td.rain(1.26, False), "1.3")
        self.assertEqual(td.rain(2.54, True), "0.10")

    def test_pressure(self):
        self.assertEqual(td.pressure(1013.6, False), "1014")
        self.assertEqual(td.pressure(1013.25, True), "29.92")

    def test_units(self):
        self.assertEqual((td.temp_unit(False), td.temp_unit(True)), ("C", "F"))
        self.assertEqual((td.speed_unit(False), td.speed_unit(True)), ("km/h", "mph"))
        self.assertEqual((td.rain_unit(False), td.rain_unit(True)), ("mm", "in"))
        self.assertEqual((td.pressure_unit(False), td.pressure_unit(True)), ("hPa", "inHg"))

    def test_clock(self):
        self.assertEqual(td.clock(0, True), "00:00")
        self.assertEqual(td.clock(0, False), "12:00 AM")
        self.assertEqual(td.clock(13 * 60 + 5, False), "1:05 PM")
        self.assertEqual(td.clock(12 * 60, False), "12:00 PM")
        self.assertEqual(td.clock(1440 + 30, True), "00:30")  # wraps past midnight
        self.assertEqual(td.clock(719.9, False), "11:59 AM")  # fractional minutes are fine

    def test_hour_text(self):
        self.assertEqual(td.hour_text(0, True), "00:00")
        self.assertEqual(td.hour_text(15, True), "15:00")
        self.assertEqual(td.hour_text(0, False), "12 AM")
        self.assertEqual(td.hour_text(12, False), "12 PM")
        self.assertEqual(td.hour_text(13, False), "1 PM")

    def test_duration(self):
        self.assertEqual(td.duration(473), "7h 53m")
        self.assertEqual(td.duration(65), "1h 05m")
        self.assertEqual(td.duration(0), "0h 00m")


class WeatherParsingTests(unittest.TestCase):
    def setUp(self):
        self.wx = weather()

    def test_current_conditions(self):
        wx = self.wx
        self.assertEqual(wx.clock, 19 * 60)
        self.assertEqual(wx.date, (2026, 12, 21))
        self.assertAlmostEqual(wx.temp, 12.4)
        self.assertAlmostEqual(wx.feels, 10.9)
        self.assertFalse(wx.is_day)
        self.assertEqual((wx.label, wx.kind), ("Partly cloudy", td.PARTLY))
        self.assertEqual(wx.wind_dir, 250)
        self.assertEqual(wx.timezone, "GMT")

    def test_hourly_series_line_up(self):
        wx = self.wx
        self.assertEqual(len(wx.h_hour), 24)
        self.assertEqual(wx.h_hour[0], 19)
        self.assertEqual(wx.h_hour[5], 0)  # rolls past midnight
        for name in ("h_temp", "h_pop", "h_code", "h_day", "h_wind", "h_hum", "h_press", "h_cloud", "h_uv"):
            self.assertEqual(len(getattr(wx, name)), 24, name)

    def test_daily_series_line_up(self):
        wx = self.wx
        for name in ("d_date", "d_code", "d_max", "d_min", "d_rise", "d_set", "d_uv", "d_rain", "d_pop", "d_wind"):
            self.assertEqual(len(getattr(wx, name)), 7, name)
        self.assertEqual(wx.d_rise[0], 7 * 60 + 58)
        self.assertEqual(wx.d_set[0], 15 * 60 + 53)

    def test_day_names_and_dates(self):
        wx = self.wx
        self.assertEqual(wx.short_day(0), "Today")
        self.assertEqual(wx.short_day(1), "Tue")
        self.assertEqual(wx.long_day(0), "Today")
        self.assertEqual(wx.long_day(1), "Tomorrow")
        self.assertEqual(wx.long_day(2), "Wednesday")
        self.assertEqual(wx.date_text(3), "Thu 24 Dec")

    def test_moon_on(self):
        wx = self.wx
        self.assertEqual(wx.moon_on(0), wx.moon)
        self.assertEqual(wx.moon_on(2), td.moon_phase(2026, 12, 23))

    def test_missing_values_get_defaults(self):
        wx = weather(
            current={"temperature_2m": None, "apparent_temperature": None, "pressure_msl": None},
            hourly={"temperature_2m": [None] + [5.0] * 23},
        )
        self.assertEqual(wx.temp, 0)
        self.assertEqual(wx.feels, 0)  # feels-like falls back to the temperature
        self.assertEqual(wx.pressure, 1013)
        self.assertEqual(wx.h_temp[0], 0)

    def test_saved_copy_from_an_older_version_still_loads(self):
        raw = fixtures.without(
            fixtures.forecast(),
            "wind_speed_10m", "relative_humidity_2m", "pressure_msl", "cloud_cover", "uv_index",
            daily_keys=("wind_speed_10m_max",),
        )
        wx = td.Weather(raw, fixtures.PLACE)
        self.assertEqual(wx.h_wind, [0] * 24)
        self.assertEqual(wx.h_hum, [0] * 24)
        self.assertEqual(wx.h_press, [wx.pressure] * 24)
        self.assertEqual(wx.d_wind, [0] * 7)

    def test_series_with_the_wrong_length_use_defaults(self):
        wx = weather(hourly={"wind_speed_10m": [1, 2, 3]})
        self.assertEqual(wx.h_wind, [0] * 24)

    def test_timezone_fallbacks(self):
        raw = fixtures.forecast()
        del raw["timezone_abbreviation"]
        self.assertEqual(td.Weather(raw, fixtures.PLACE).timezone, "Europe/London")
        del raw["timezone"]
        self.assertEqual(td.Weather(raw, fixtures.PLACE).timezone, "")


class OutlookTests(unittest.TestCase):
    def hours(self, **at):
        """24 hourly codes: dry by default, with {index: code} overrides."""
        codes = [2] * 24
        for i, code in at.items():
            codes[int(i[1:])] = code
        return codes

    def check(self, wx, head, advice=None, tone=None, h24=True):
        got = td.outlook(wx, h24)
        self.assertEqual(got[0], head)
        if advice is not None:
            self.assertEqual(got[1], advice)
        if tone is not None:
            self.assertEqual(got[2], tone)

    def test_dry_and_mild(self):
        self.check(weather(current={"apparent_temperature": 20}), "Dry for the next 24 hours", "Lovely out, enjoy it", "calm")

    def test_rain_on_the_way(self):
        pop = [0] * 24
        pop[6] = 70
        wx = weather(hourly={"weather_code": self.hours(i6=61), "precipitation_probability": pop})
        self.check(wx, "Rain from 01:00", "Take an umbrella or a rain jacket", "rain")
        self.check(wx, "Rain from 1 AM", h24=False)

    def test_unlikely_rain_is_ignored(self):
        pop = [0] * 24
        pop[6] = 10
        wx = weather(current={"apparent_temperature": 20}, hourly={"weather_code": self.hours(i6=61), "precipitation_probability": pop})
        self.check(wx, "Dry for the next 24 hours", tone="calm")

    def test_raining_now_then_clearing(self):
        wx = weather(current={"weather_code": 63}, hourly={"weather_code": [63] * 4 + [2] * 20})
        self.check(wx, "Dry again from 23:00", tone="rain")

    def test_raining_all_day(self):
        wx = weather(current={"weather_code": 63}, hourly={"weather_code": [63] * 24})
        self.check(wx, "Wet for the next 24 hours", tone="rain")

    def test_storm_ahead(self):
        pop = [0] * 24
        pop[9] = 60
        wx = weather(hourly={"weather_code": self.hours(i9=95), "precipitation_probability": pop})
        self.check(wx, "Storms from 04:00", "Storms about, best stay indoors", "storm")

    def test_a_storm_later_overrides_rain_now(self):
        wx = weather(current={"weather_code": 63}, hourly={"weather_code": [63] * 10 + [95] + [2] * 13})
        self.check(wx, "Dry again from 06:00", "Storms about, best stay indoors", "storm")

    def test_snow_ahead(self):
        pop = [0] * 24
        pop[3] = 80
        wx = weather(hourly={"weather_code": self.hours(i3=73), "precipitation_probability": pop})
        self.check(wx, "Snow from 22:00", "Snow ahead, wrap up warm", "snow")

    def test_high_chance_without_a_wet_code(self):
        pop = [0] * 24
        pop[8] = 65
        self.check(weather(hourly={"precipitation_probability": pop}), "65% chance of rain around 03:00", tone="rain")

    def test_wind_warnings(self):
        self.check(weather(current={"wind_speed_10m": 50}), "Dry for the next 24 hours", "Blustery, hold on to your hat", "wind")
        self.check(weather(current={"wind_gusts_10m": 75}), "Dry for the next 24 hours", tone="wind")

    def test_rain_outranks_wind(self):
        wx = weather(current={"weather_code": 63, "wind_speed_10m": 60})
        self.assertEqual(td.outlook(wx, True)[2], "rain")

    def test_temperature_bands(self):
        cases = ((-3, "Freezing out, wrap up warm", "cold"), (5, "Chilly, wear a warm coat", "cold"),
                 (12, "A light jacket will do", "cold"), (20, "Lovely out, enjoy it", "calm"),
                 (29, "Warm, light clothes are best", "hot"), (34, "Very hot, stay cool and hydrated", "hot"))
        for feels, advice, tone in cases:
            got = td.outlook(weather(current={"apparent_temperature": feels}), True)
            self.assertEqual(got[1:], (advice, tone), feels)

    def test_strong_sun_only_by_day(self):
        sunny = {"apparent_temperature": 20, "is_day": 1}
        self.assertEqual(td.outlook(weather(current=sunny, daily={"uv_index_max": [8] * 7}), True)[2], "sun")
        night = dict(sunny, is_day=0)
        self.assertEqual(td.outlook(weather(current=night, daily={"uv_index_max": [8] * 7}), True)[2], "calm")


class TrendTests(unittest.TestCase):
    def test_rising_falling_steady(self):
        self.assertEqual(td.trend([1, 2, 3, 4, 5, 6, 9], 4), "Rising")
        self.assertEqual(td.trend([9, 2, 3, 4, 5, 6, 1], 4), "Falling")
        self.assertEqual(td.trend([5, 5, 5, 5, 5, 5, 6], 4), "Steady")

    def test_threshold_is_inclusive(self):
        self.assertEqual(td.trend([0, 0, 0, 0, 0, 0, 4], 4), "Rising")
        self.assertEqual(td.trend([4, 0, 0, 0, 0, 0, 0], 4), "Falling")

    def test_short_series_use_their_last_value(self):
        self.assertEqual(td.trend([1, 9], 4), "Rising")
        self.assertEqual(td.trend([3], 4), "Steady")


if __name__ == "__main__":
    unittest.main()
