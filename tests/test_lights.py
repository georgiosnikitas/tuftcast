import unittest

import support  # noqa: F401
import tc_data as td
import tc_lights as lights


class WeatherLightsTests(unittest.TestCase):
    def test_all_patterns_are_bounded_and_continuous(self):
        for kind in range(8):
            previous = lights.weather(kind, 0)
            for t in range(10, 12001, 10):
                current = lights.weather(kind, t)
                self.assertEqual(len(current), 4)
                self.assertTrue(all(0 <= level <= lights.PEAK for level in current), (kind, t, current))
                self.assertLess(max(abs(a - b) for a, b in zip(previous, current)), 0.02, (kind, t))
                previous = current

    def test_steady_and_breathing_conditions_are_distinct(self):
        clear = lights.weather(td.CLEAR, 0)
        cloudy = lights.weather(td.CLOUDY, 0)
        self.assertGreater(clear[0], cloudy[0])
        self.assertEqual(clear, lights.weather(td.CLEAR, 3000))
        self.assertEqual(cloudy, lights.weather(td.CLOUDY, 3000))
        self.assertGreater(lights.weather(td.PARTLY, 3000)[0], lights.weather(td.PARTLY, 0)[0])
        self.assertGreater(lights.weather(td.FOG, 5000)[0], lights.weather(td.FOG, 0)[0])
        self.assertNotEqual(lights.weather(td.PARTLY, 3000), lights.weather(td.FOG, 3000))

    def test_rain_and_drizzle_sweep_and_snow_twinkles_independently(self):
        for kind, period in ((td.DRIZZLE, 5600), (td.RAIN, 3000)):
            start = lights.weather(kind, 0)
            shifted = lights.weather(kind, period // 4)
            self.assertEqual(len(set(round(level, 6) for level in start)), 3)
            self.assertAlmostEqual(start[0], shifted[1])
        self.assertGreater(len(set(lights.weather(td.SNOW, 1000))), 1)
        self.assertNotEqual(lights.weather(td.SNOW, 1000), lights.weather(td.SNOW, 2000))

    def test_storm_double_pulse_has_a_pause(self):
        low = lights.weather(td.STORM, 0)[0]
        self.assertGreater(lights.weather(td.STORM, 600)[0], low)
        self.assertAlmostEqual(lights.weather(td.STORM, 1300)[0], low)
        self.assertGreater(lights.weather(td.STORM, 2100)[0], low)
        self.assertAlmostEqual(lights.weather(td.STORM, 4000)[0], low)
