import builtins
import sys
import types
import unittest
from unittest import mock

import support
import fixtures
from support import frame

RAW = fixtures.forecast()
PLACE = fixtures.PLACE
PLACES = ["Paris, France", "Rome", "Oslo", "Lima"]


def job(value=None, error=None, frames=1):
    """A stand-in for a tc_net generator: yields `frames` times, then returns or raises."""

    def make(*_args):
        for _ in range(frames):
            yield
        if error is not None:
            raise error
        return value

    return make


class AppCase(unittest.TestCase):
    def setUp(self):
        self.mod, self.badge = support.load_app(PLACES)
        self.app = self.mod.app
        self.net = self.mod.tc_net

    def patch_net(self, locate=None, forecast=None, geocode=None, connect=None):
        patches = {
            "connect": connect or job(),
            "locate": locate or job(PLACE),
            "forecast": mock.Mock(side_effect=forecast or job(RAW)),
            "geocode": mock.Mock(side_effect=geocode or job(PLACE)),
        }
        for name, replacement in patches.items():
            patcher = mock.patch.object(self.net, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        return patches

    def ready(self, raw=None):
        """Gives the app a forecast to show, with page drawing stubbed out for speed."""
        self.app.show(raw or RAW, PLACE, False)
        self.app.start_at = None
        self.app.render = mock.Mock()
        return self.app

    def step(self, dt=16, **events):
        frame(self.app, self.badge, dt, **events)

    def run_until(self, done, limit=300, dt=16):
        for _ in range(limit):
            if done():
                return
            self.step(dt)
        self.fail("gave up waiting")

    def settle(self):
        self.run_until(lambda: self.app.anim is None and self.app.want is None, dt=100)


class NavigationTests(AppCase):
    def tap_down(self, hold=80):
        self.step(press=("DOWN",))
        self.step(hold, release=("DOWN",))
        self.settle()

    def test_tap_down_goes_to_the_next_screen(self):
        self.ready()
        self.tap_down()
        self.assertEqual(self.app.page, 1)

    def test_down_wraps_around_after_the_last_screen(self):
        self.ready()
        for _ in range(6):
            self.tap_down()
        self.assertEqual(self.app.page, 0)

    def test_a_300_ms_press_still_counts_as_a_tap(self):
        self.ready()
        self.step(press=("DOWN",))
        self.step(300)
        self.assertEqual(self.app.page, 0)
        self.step(10, release=("DOWN",))
        self.settle()
        self.assertEqual(self.app.page, 1)

    def test_holding_down_goes_back_exactly_once(self):
        self.ready()
        self.step(press=("DOWN",))
        self.step(449)
        self.assertIsNone(self.app.want)
        self.assertIsNone(self.app.anim)
        self.step(1)  # 450 ms: the hold registers
        self.settle()
        self.assertEqual(self.app.page, 5)  # 0 wraps backwards to the last screen
        self.step(2000)
        self.step(release=("DOWN",))  # letting go afterwards does nothing more
        self.settle()
        self.assertEqual(self.app.page, 5)

    def test_a_long_hold_does_not_repeat(self):
        self.ready()
        self.step(press=("DOWN",))
        for _ in range(40):
            self.step(100)
        self.settle()
        self.assertEqual(self.app.page, 5)

    def test_up_steps_through_the_views_and_wraps(self):
        self.ready()
        self.app.page = 2  # Week: the seven days plus the overview
        seen = []
        for _ in range(9):
            self.step(press=("UP",))
            seen.append(self.app.sub)
        self.assertEqual(seen, [1, 2, 3, 4, 5, 6, 7, 0, 1])

    def test_up_on_a_two_view_screen_toggles(self):
        self.ready()
        seen = []
        for _ in range(3):
            self.step(press=("UP",))
            seen.append(self.app.sub)
        self.assertEqual(seen, [1, 0, 1])

    def test_up_never_changes_the_screen(self):
        self.ready()
        for _ in range(5):
            self.step(press=("UP",))
            self.step(100, release=("UP",))
        self.settle()
        self.assertEqual(self.app.page, 0)

    def test_location_has_lights_buttons_and_coffee_views_and_draws_them(self):
        self.ready()
        self.app.page = 5
        seen = []
        for _ in range(5):
            self.step(press=("UP",))
            seen.append(self.app.sub)
            for _frame in range(8):  # let the view's entrance animation run through its frames
                self.step(60)
        self.assertEqual(seen, [1, 2, 3, 0, 1])

    def test_leaving_a_screen_resets_its_view(self):
        self.ready()
        self.step(press=("UP",))
        self.assertEqual(self.app.sub, 1)
        self.tap_down()
        self.assertEqual((self.app.page, self.app.sub), (1, 0))

    def test_up_is_ignored_while_sliding(self):
        self.ready()
        self.step(press=("DOWN",))
        self.step(30, release=("DOWN",))
        self.assertIsNotNone(self.app.anim)
        self.step(30, press=("UP",))
        self.assertEqual(self.app.sub, 0)
        self.settle()

    def test_an_out_of_range_view_is_clamped(self):
        self.ready()
        self.app.sub = 99
        self.step()
        self.assertEqual(self.app.sub, 0)

    def test_buttons_do_nothing_before_the_first_forecast(self):
        self.step(press=("DOWN",))
        self.step(500, release=("DOWN",))
        self.step(press=("UP",))
        self.assertEqual((self.app.page, self.app.sub), (0, 0))
        self.assertIsNone(self.app.want)

    def test_without_snapshot_memory_the_page_switches_at_once(self):
        self.ready()
        builtins.image.side_effect = MemoryError  # raised when the app asks for its two snapshot buffers
        try:
            self.step(press=("DOWN",))
            self.step(80, release=("DOWN",))
        finally:
            builtins.image.side_effect = None
        self.assertFalse(self.app.snaps)
        self.assertEqual((self.app.page, self.app.sub, self.app.anim), (1, 0, None))

    def test_the_slide_animation_draws_every_frame_without_errors(self):
        self.app.show(RAW, PLACE, False)  # real page rendering this time
        self.app.start_at = None
        self.step(press=("DOWN",))
        self.step(10, release=("DOWN",))
        for _ in range(30):
            self.step(20)
        self.assertEqual((self.app.page, self.app.anim), (1, None))
        self.step(press=("UP",))
        self.assertEqual(self.app.sub, 1)
        self.step(100)

    def slide_blits(self, hold):
        """(old screen y, new screen y) for each frame of a slide, after DOWN is tapped or held."""
        self.ready()
        self.step(press=("DOWN",))
        self.step(hold, release=("DOWN",) if hold < 450 else ())
        frames = []
        for _ in range(12):
            builtins.screen.blit.reset_mock()
            self.step(20)
            calls = builtins.screen.blit.call_args_list
            if len(calls) >= 2:  # the scene's own backdrop comes first, then the old and the new snapshot
                frames.append((calls[-2].args[2], calls[-1].args[2]))
        self.assertTrue(frames, "the slide never blitted its snapshots")
        return frames

    def test_the_old_screen_leaves_upwards_when_going_forward(self):
        frames = self.slide_blits(10)
        self.assertTrue(all(old <= 0 and new >= 0 for old, new in frames))  # old moves up, new rises from below
        self.assertLess(frames[-1][0], 0)
        self.assertGreater(frames[0][1], 0)

    def test_the_old_screen_leaves_downwards_when_going_back(self):
        frames = self.slide_blits(450)
        self.assertTrue(all(old >= 0 and new <= 0 for old, new in frames))  # old moves down, new drops from above
        self.assertGreater(frames[-1][0], 0)
        self.assertLess(frames[0][1], 0)


class ButtonTests(AppCase):
    def test_a_switches_units_and_remembers(self):
        self.ready()
        self.assertFalse(self.mod.imperial())
        self.step(press=("A",))
        self.assertTrue(self.mod.imperial())
        self.assertEqual(support.FakeState.saved["tufycast"]["units"], "imperial")
        self.step(press=("A",))
        self.assertFalse(self.mod.imperial())

    def test_a_is_ignored_before_there_is_a_forecast(self):
        self.step(press=("A",))
        self.assertIsNone(self.mod.store["units"])

    def test_units_default_comes_from_the_config(self):
        with mock.patch.object(self.mod.config, "UNITS", "imperial"):
            self.assertTrue(self.mod.imperial())

    def test_weather_lights_menu_toggles_and_remembers_without_changing_units(self):
        self.ready()
        self.app.page = 5
        self.step(press=("UP",))
        self.assertEqual(self.app.sub, 1)
        self.step(press=("A",))
        self.assertFalse(self.mod.store["weather_lights"])
        self.assertFalse(support.FakeState.saved["tufycast"]["weather_lights"])
        self.assertIsNone(self.mod.store["units"])
        self.assertEqual(self.app.toast_msg, "Weather lights off")
        self.step(press=("A",))
        self.assertTrue(support.FakeState.saved["tufycast"]["weather_lights"])
        self.assertEqual(self.app.toast_msg, "Weather lights on")
        self.step(press=("UP",))
        self.step(press=("A",))
        self.assertTrue(self.mod.imperial())

    def test_saved_weather_light_preference_is_loaded(self):
        def load(_name, store):
            store.update({"weather_lights": False})

        with mock.patch.object(support.FakeState, "load", side_effect=load):
            mod, _badge = support.load_app(PLACES)
        self.assertFalse(mod.store["weather_lights"])

    def test_b_starts_a_manual_refresh(self):
        self.patch_net()
        self.ready()
        self.step(press=("B",))
        self.assertTrue(self.app.manual)
        self.assertIsNotNone(self.app.job)

    def test_b_is_ignored_while_a_refresh_is_running(self):
        self.patch_net(connect=job(frames=50))
        self.ready()
        self.step(press=("B",))
        running = self.app.job
        self.step(press=("B",))
        self.assertIs(self.app.job, running)

    def test_c_moves_to_the_next_place_and_wraps(self):
        self.patch_net()
        self.ready()
        seen = []
        for _ in range(len(PLACES) + 1):
            self.step(press=("C",))
            seen.append(self.app.loc)
        self.assertEqual(seen, [1, 2, 3, 4, 0])
        self.assertEqual(support.FakeState.saved["tufycast"]["loc"], 0)

    def test_c_resets_the_screen_and_cancels_a_refresh(self):
        self.patch_net(connect=job(frames=50))
        self.ready()
        self.app.page, self.app.sub = 3, 2
        self.step(press=("B",))
        self.assertIsNotNone(self.app.job)
        self.step(press=("DOWN",))
        self.step(press=("C",))
        app = self.app
        self.assertEqual((app.loc, app.page, app.sub), (1, 0, 0))
        self.assertIsNone(app.job)
        self.assertIsNone(app.wx)
        self.assertIsNone(app.down_at)
        self.assertEqual(app.status, "Loading Paris...")

    def test_place_names(self):
        self.assertEqual(self.app.place_name(0), "My location")
        self.assertEqual(self.app.place_name(1), "Paris")  # the country part is dropped
        self.assertEqual(self.app.place_name(2), "Rome")

    def test_c_does_nothing_without_extra_places(self):
        self.mod.PLACES = []
        self.ready()
        self.step(press=("C",))
        self.assertEqual(self.app.loc, 0)
        self.assertIsNotNone(self.app.wx)


class FetchTests(AppCase):
    def test_case_lights_breathe_until_a_fetch_succeeds_fails_or_is_canceled(self):
        self.mod.store["weather_lights"] = False
        for outcome in ("success", "failure", "cancel"):
            with self.subTest(outcome=outcome):
                app = self.mod.App()
                with mock.patch.object(app, "fetch", job((PLACE, RAW),
                        error=ValueError("test failure") if outcome == "failure" else None, frames=5)):
                    def tick(dt, **events):
                        frame(app, self.badge, dt, **events)
                        return self.badge.light

                    self.assertEqual(tick(16), 0)
                    rising = tick(550)
                    peak = tick(550)
                    falling = tick(550)
                    self.assertGreater(rising, 0)
                    self.assertGreater(peak, rising)
                    self.assertLess(peak, 0.4)
                    self.assertAlmostEqual(falling, rising)
                    if outcome == "cancel":
                        self.assertEqual(tick(16, press=("C",)), falling)
                        app.start_at = None
                    else:
                        self.assertGreater(tick(16), 0)
                        self.assertGreater(tick(16), 0)
                        falling = self.badge.light
                        self.assertEqual(tick(16), falling)
                    self.assertIsNone(app.job)
                    self.assertEqual(app.failed, outcome == "failure")
                    self.assertGreater(tick(250), 0)
                    self.assertLess(self.badge.light, falling)
                    self.assertEqual(tick(250), 0)

    def test_weather_mood_yields_to_fetch_and_resumes_afterward(self):
        self.ready()
        self.patch_net(connect=job(frames=5))
        self.step()
        self.step(500)
        before = self.badge.lights
        self.assertGreater(max(before), 0)
        self.step(press=("B",))
        self.assertEqual(self.badge.lights, before)
        self.step(1100)
        self.assertAlmostEqual(self.badge.light, self.mod.LIGHT_PEAK)
        self.run_until(lambda: self.app.job is None)
        finished = self.badge.lights
        self.step(500)
        for actual, expected in zip(self.badge.lights, self.mod.tc_lights.weather(self.app.wx.kind, self.badge.ticks)):
            self.assertAlmostEqual(actual, expected)
        self.assertNotEqual(self.badge.lights, finished)

    def test_no_weather_and_disabled_mood_fade_to_off_but_fetch_still_lights(self):
        self.ready()
        self.step()
        self.step(500)
        self.assertGreater(max(self.badge.lights), 0)
        self.mod.store["weather_lights"] = False
        before = self.badge.lights
        self.step()
        self.assertEqual(self.badge.lights, before)
        self.step(250)
        self.assertTrue(all(0 <= now <= prev for now, prev in zip(self.badge.lights, before)))
        self.step(250)
        self.assertEqual(self.badge.lights, (0.0,) * 4)
        self.patch_net(connect=job(frames=5))
        self.step(press=("B",))
        self.step(1100)
        self.assertGreater(self.badge.light, 0)
        self.app.cancel()
        self.app.wx = None
        self.step()
        self.step(500)
        self.assertEqual(self.badge.lights, (0.0,) * 4)

    def test_weather_changes_crossfade_and_do_not_depend_on_day_or_night(self):
        self.ready(raw=fixtures.forecast(current={"weather_code": 0, "is_day": 1}))
        self.step()
        self.step(500)
        clear = self.badge.lights
        self.app.show(fixtures.forecast(current={"weather_code": 3, "is_day": 1}), PLACE, False)
        self.step()
        self.assertEqual(self.badge.lights, clear)
        self.step(250)
        middle = self.badge.lights
        self.assertTrue(all(0.07 < level < 0.15 for level in middle))
        self.step(250)
        self.assertTrue(all(abs(level - 0.07) < 1e-8 for level in self.badge.lights))
        self.app.show(fixtures.forecast(current={"weather_code": 3, "is_day": 0}), PLACE, False)
        self.step(500)
        self.assertTrue(all(abs(level - 0.07) < 1e-8 for level in self.badge.lights))

    def test_header_updates_with_sampled_signal_and_remaining_battery(self):
        self.ready()
        self.badge.battery = 37
        with mock.patch.object(self.net, "signal_bars", side_effect=[2, 0]) as signal, \
                mock.patch.object(self.mod.pg, "header") as header:
            self.step()
            self.assertEqual(header.call_args.args[-2:], (37, 2))
            self.step(dt=500)
            signal.assert_called_once()
            self.step(dt=1500)
            self.assertEqual(header.call_args.args[-2:], (37, 0))

    def test_unreachable_wifi_shows_app_error_and_manual_retry_recovers(self):
        wlan = mock.Mock()
        wlan.isconnected.return_value = False
        wlan.status.return_value = -2
        network = types.SimpleNamespace(STA_IF=0, WLAN=mock.Mock(return_value=wlan))
        secrets = types.SimpleNamespace(WIFI_SSID="test network", WIFI_PASSWORD="test password")
        with mock.patch.dict(sys.modules, {"network": network, "secrets": secrets}), \
                mock.patch.object(self.net, "locate", job(PLACE)), \
                mock.patch.object(self.net, "forecast", job(RAW)), \
                mock.patch.object(self.mod.pg, "failure") as failure:
            self.run_until(lambda: self.app.failed)
            self.assertEqual(self.app.error, ("Can't get the weather", "Wi-Fi network not found"))
            failure.assert_called_with("Can't get the weather", "Wi-Fi network not found", self.badge.ticks)
            wlan.isconnected.return_value = True
            self.step(press=("B",))
            self.run_until(lambda: self.app.wx is not None)
            self.assertFalse(self.app.failed)
            self.assertIsNone(self.app.error)

    def test_unreachable_wifi_offers_saved_forecast_before_retry(self):
        self.app.show(RAW, PLACE, True)
        wlan = mock.Mock()
        wlan.isconnected.return_value = False
        wlan.status.return_value = -2
        network = types.SimpleNamespace(STA_IF=0, WLAN=mock.Mock(return_value=wlan))
        secrets = types.SimpleNamespace(WIFI_SSID="test network", WIFI_PASSWORD="test password")
        with mock.patch.dict(sys.modules, {"network": network, "secrets": secrets}), \
                mock.patch.object(self.mod.pg, "failure") as failure:
            self.run_until(lambda: self.app.failed)
            self.assertIsNotNone(self.app.wx)
            self.assertTrue(self.app.stale)
            self.assertEqual(self.app.error, ("Can't get the weather", "Wi-Fi network not found"))
            failure.assert_called_with("Can't get the weather", "Wi-Fi network not found",
                                       self.badge.ticks, "Press B to view offline")
            wlan.connect.reset_mock()
            self.step(press=("B",))
            self.assertIsNone(self.app.error)
            self.assertEqual(self.app.ctx.updated, "Saved copy")
            self.assertTrue(self.app.failed)
            wlan.connect.assert_not_called()
            self.step(press=("B",))
            self.run_until(lambda: self.app.failed)
            self.assertIsNotNone(self.app.error)
            wlan.connect.assert_called_once()

    def test_background_retry_does_not_interrupt_offline_view(self):
        self.patch_net(forecast=job(error=self.net.NetError("offline")))
        self.app.show(RAW, PLACE, True)
        self.run_until(lambda: self.app.failed)
        self.step(press=("B",))
        self.assertIsNone(self.app.error)
        self.step(self.mod.RETRY_MS)
        self.run_until(lambda: self.app.job is None)
        self.assertTrue(self.app.failed)
        self.assertIsNone(self.app.error)
        self.assertTrue(self.app.stale)

    def test_offline_view_can_be_opened_during_an_automatic_retry(self):
        self.patch_net(forecast=job(error=self.net.NetError("offline"), frames=3))
        self.app.show(RAW, PLACE, True)
        self.run_until(lambda: self.app.failed)
        self.step(self.mod.RETRY_MS)
        self.assertIsNotNone(self.app.job)
        self.step(press=("B",))
        self.assertIsNone(self.app.error)
        self.assertTrue(self.app.offline)
        self.run_until(lambda: self.app.job is None)
        self.assertIsNone(self.app.error)

    def test_successful_background_retry_exits_offline_mode(self):
        self.patch_net(forecast=job(error=self.net.NetError("offline")))
        self.app.show(RAW, PLACE, True)
        self.run_until(lambda: self.app.failed)
        self.step(press=("B",))
        self.patch_net()
        self.step(self.mod.RETRY_MS)
        self.run_until(lambda: not self.app.failed)
        self.assertFalse(self.app.stale)
        self.assertFalse(self.app.offline)
        self.assertIsNone(self.app.error)

    def test_first_launch_finds_the_location_and_shows_the_weather(self):
        net = self.patch_net()
        self.run_until(lambda: self.app.wx is not None)
        store = self.mod.store
        self.assertEqual(self.app.wx.place["name"], "Testville")
        self.assertEqual((store["place"], store["raw"], store["raw_loc"], store["auto"]), (PLACE, RAW, 0, PLACE))
        net["forecast"].assert_called_once_with(51.5, -0.12)
        net["geocode"].assert_not_called()
        self.assertEqual(self.app.toast_msg, "DOWN: next screen, UP: more")
        self.assertFalse(store["hint"])
        self.assertFalse(self.app.stale)
        self.assertEqual(support.FakeState.saved["tufycast"]["raw"], RAW)

    def test_the_hint_is_only_shown_once(self):
        self.patch_net()
        self.run_until(lambda: self.app.wx is not None)
        self.step(press=("B",))
        self.run_until(lambda: self.app.job is None)
        self.assertEqual(self.app.toast_msg, "Weather updated")

    def test_a_saved_place_is_geocoded_once_then_remembered(self):
        net = self.patch_net()
        self.ready()
        self.step(press=("C",))
        self.run_until(lambda: self.app.wx is not None, dt=100)
        net["geocode"].assert_called_once_with("Paris, France")
        self.assertEqual(self.mod.store["geo"]["Paris, France"], PLACE)
        self.assertEqual(self.mod.store["raw_loc"], 1)
        for _ in range(4):  # around the loop and back to Paris
            self.step(press=("C",))
        self.run_until(lambda: self.app.wx is not None, dt=100)
        net["geocode"].assert_called_once()

    def test_a_failed_ip_lookup_falls_back_to_the_last_known_spot(self):
        self.mod.store["auto"] = dict(PLACE, name="Lastknown")
        self.patch_net(locate=job(error=self.net.NetError("down")))
        self.run_until(lambda: self.app.wx is not None)
        self.assertEqual(self.app.wx.place["name"], "Lastknown")

    def test_a_failed_ip_lookup_with_no_fallback_shows_the_error(self):
        self.patch_net(locate=job(error=self.net.NetError("Could not find your location")))
        self.run_until(lambda: self.app.error is not None)
        self.assertEqual(self.app.error, ("Can't get the weather", "Could not find your location"))
        self.assertTrue(self.app.failed)
        self.assertIsNone(self.app.wx)

    def test_error_messages(self):
        cases = (
            (self.net.NetError("HTTP 500"), "HTTP 500"),
            (OSError(-202), "Network problem (-202)"),
            (ValueError("boom"), "ValueError: boom"),
        )
        for error, detail in cases:
            with self.subTest(detail=detail):
                self.setUp()
                self.patch_net(forecast=job(error=error))
                self.run_until(lambda: self.app.error is not None)
                self.assertEqual(self.app.error, ("Can't get the weather", detail))

    def test_it_retries_a_failed_fetch_after_two_minutes(self):
        self.patch_net(forecast=job(error=self.net.NetError("HTTP 500")))
        self.run_until(lambda: self.app.failed)
        self.assertIsNone(self.app.job)
        self.step(self.mod.RETRY_MS - 1000)
        self.assertIsNone(self.app.job)
        self.step(1500)
        self.assertIsNotNone(self.app.job)

    def test_pressing_b_after_an_error_tries_again(self):
        self.patch_net(forecast=job(error=self.net.NetError("HTTP 500")))
        self.run_until(lambda: self.app.failed)
        self.patch_net()
        self.step(press=("B",))
        self.assertIsNone(self.app.error)
        self.run_until(lambda: self.app.wx is not None)
        self.assertFalse(self.app.failed)

    def test_a_failed_manual_refresh_offers_the_forecast_offline(self):
        self.patch_net(forecast=job(error=self.net.NetError("HTTP 500")))
        self.ready()
        self.step(press=("B",))
        self.run_until(lambda: self.app.job is None)
        self.assertIsNotNone(self.app.wx)
        self.assertEqual(self.app.error, ("Can't get the weather", "HTTP 500"))
        self.assertTrue(self.app.failed)

    def test_a_failed_background_refresh_offers_the_forecast_offline(self):
        self.patch_net(forecast=job(error=self.net.NetError("HTTP 500")))
        self.ready()
        self.step(self.mod.REFRESH_MS + 1000)
        self.run_until(lambda: self.app.job is None)
        self.assertIsNotNone(self.app.wx)
        self.assertEqual(self.app.error, ("Can't get the weather", "HTTP 500"))

    def test_a_reply_that_cannot_be_parsed_never_reaches_the_saved_copy(self):
        self.patch_net(forecast=job({"current": {"time": "garbled"}}))
        self.run_until(lambda: self.app.failed)
        self.assertIsNone(self.mod.store["raw"])
        self.assertIsNone(self.app.wx)
        self.assertIsNotNone(self.app.error)

    def test_a_good_forecast_is_kept_when_a_later_reply_is_bad(self):
        self.patch_net(forecast=job({"current": {"time": "garbled"}}))
        self.ready()
        self.mod.store["raw"] = RAW
        self.step(press=("B",))
        self.run_until(lambda: self.app.job is None)
        self.assertIs(self.mod.store["raw"], RAW)
        self.assertEqual(self.app.wx.place["name"], "Testville")

    def test_it_refreshes_by_itself_on_schedule(self):
        self.patch_net()
        self.ready()
        self.step(self.mod.REFRESH_MS - 1000)
        self.assertIsNone(self.app.job)
        self.step(1500)
        self.assertIsNotNone(self.app.job)

    def test_automatic_refresh_can_be_turned_off(self):
        self.patch_net()
        self.mod.REFRESH_MS = 0
        self.ready()
        self.step(10 * 60 * 60 * 1000)
        self.assertIsNone(self.app.job)


class SavedCopyTests(AppCase):
    def start_again(self, **store):
        self.mod.store.update(store)
        return self.mod.App()

    def test_a_saved_forecast_shows_straight_away(self):
        app = self.start_again(raw=RAW, place=PLACE, raw_loc=0, loc=0)
        self.assertEqual(app.wx.place["name"], "Testville")
        self.assertTrue(app.stale)
        app.prepare(self.badge.ticks)
        self.assertEqual(app.ctx.updated, "Saved copy")

    def test_a_saved_copy_for_another_place_is_not_used(self):
        app = self.start_again(raw=RAW, place=PLACE, raw_loc=0, loc=2)
        self.assertEqual(app.loc, 2)
        self.assertIsNone(app.wx)

    def test_a_damaged_saved_copy_is_ignored(self):
        app = self.start_again(raw={"current": {}}, place=PLACE, raw_loc=0, loc=0)
        self.assertIsNone(app.wx)

    def test_an_impossible_saved_place_index_resets(self):
        app = self.start_again(loc=99)
        self.assertEqual(app.loc, 0)

    def test_a_saved_copy_is_refreshed_once_online(self):
        self.patch_net()
        app = self.start_again(raw=RAW, place=PLACE, raw_loc=0, loc=0)
        self.app = app
        self.run_until(lambda: not app.stale)
        self.assertFalse(app.stale)


class UpdatedTextTests(AppCase):
    def updated(self, minutes):
        self.ready()
        self.app.fetched = self.badge.ticks - minutes * 60000
        self.app.prepare(self.badge.ticks)
        return self.app.ctx.updated

    def test_wording(self):
        self.assertEqual(self.updated(0), "Just now")
        self.assertEqual(self.updated(5), "5 min ago")
        self.assertEqual(self.updated(89), "89 min ago")
        self.assertEqual(self.updated(90), "1 h ago")
        self.assertEqual(self.updated(310), "5 h ago")

    def test_source_follows_the_place(self):
        self.ready()
        self.app.prepare(self.badge.ticks)
        self.assertEqual(self.app.ctx.source, "IP address")
        self.app.loc = 1
        self.app.prepare(self.badge.ticks)
        self.assertEqual(self.app.ctx.source, "Saved place")


if __name__ == "__main__":
    unittest.main()
