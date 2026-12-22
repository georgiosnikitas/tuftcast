import sys
import types
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

import support
import fixtures

support.install_firmware()
import tc_net  # noqa: E402 - needs the stub `wifi` module installed above


def drive(gen, limit=1000):
    """Runs a generator to completion like the app does (one next() per frame).
    Returns (return value, number of frames it yielded)."""
    frames = 0
    while True:
        try:
            next(gen)
        except StopIteration as done:
            return done.value, frames
        frames += 1
        if frames > limit:
            raise AssertionError("generator never finished")


def fake_get_json(replies, calls=None):
    """A stand-in for tc_net.get_json that answers by host. A value that is an Exception is raised."""

    def get_json(host, path, tls=True):
        if calls is not None:
            calls.append((host, path, tls))
        yield
        reply = replies[host]
        if isinstance(reply, Exception):
            raise reply
        return reply

    return get_json


class QuoteTests(unittest.TestCase):
    def test_plain_text_is_untouched(self):
        self.assertEqual(tc_net.quote("London"), "London")
        self.assertEqual(tc_net.quote("a-b_c.d~e9"), "a-b_c.d~e9")
        self.assertEqual(tc_net.quote(""), "")

    def test_reserved_characters_are_escaped(self):
        self.assertEqual(tc_net.quote("New York"), "New%20York")
        self.assertEqual(tc_net.quote("Paris, France"), "Paris%2C%20France")
        self.assertEqual(tc_net.quote("a&b=c/d?"), "a%26b%3Dc%2Fd%3F")

    def test_non_ascii_is_escaped_as_utf8(self):
        self.assertEqual(tc_net.quote("Zürich"), "Z%C3%BCrich")
        self.assertEqual(tc_net.quote("東京"), "%E6%9D%B1%E4%BA%AC")


class CleanTests(unittest.TestCase):
    def test_ascii_passes_through(self):
        self.assertEqual(tc_net.clean("Saint-Denis 2"), "Saint-Denis 2")

    def test_accents_fold_to_ascii(self):
        self.assertEqual(tc_net.clean("Zürich"), "Zurich")
        self.assertEqual(tc_net.clean("São Paulo"), "Sao Paulo")
        self.assertEqual(tc_net.clean("Málaga"), "Malaga")
        self.assertEqual(tc_net.clean("Ångström"), "Angstrom")
        self.assertEqual(tc_net.clean("Reykjavík"), "Reykjavik")

    def test_extended_latin_names_keep_their_letters(self):
        self.assertEqual(tc_net.clean("Łódź"), "Lodz")
        self.assertEqual(tc_net.clean("İstanbul"), "Istanbul")
        self.assertEqual(tc_net.clean("Brașov"), "Brasov")
        self.assertEqual(tc_net.clean("Plzeň"), "Plzen")

    def test_ligatures_expand(self):
        self.assertEqual(tc_net.clean("Straße"), "Strasse")
        self.assertEqual(tc_net.clean("Ærø"), "AEro")
        self.assertEqual(tc_net.clean("Œuvre"), "OEuvre")
        self.assertEqual(tc_net.clean("Þórshöfn"), "Thorshofn")

    def test_other_scripts_are_dropped(self):
        self.assertEqual(tc_net.clean("東京"), "")
        self.assertEqual(tc_net.clean("Αθήνα Athens"), "Athens")

    def test_none_and_whitespace(self):
        self.assertEqual(tc_net.clean(None), "")
        self.assertEqual(tc_net.clean("  Oslo \n"), "Oslo")

    def test_fold_table_is_sound(self):
        for letter, folded in tc_net._FOLD.items():
            self.assertGreater(ord(letter), 127, letter)
            self.assertTrue(folded.isascii() and folded.isalpha(), letter)


class PlaceTests(unittest.TestCase):
    def test_normalises_fields(self):
        place = tc_net._place("Zürich", "Zürich", "ch", "47.37174", "8.54226")
        self.assertEqual(place, {"name": "Zurich", "region": "Zurich", "cc": "CH", "lat": 47.3717, "lon": 8.5423})

    def test_name_falls_back_to_region_then_unknown(self):
        self.assertEqual(tc_net._place("", "Kent", "GB", 1, 2)["name"], "Kent")
        self.assertEqual(tc_net._place(None, None, None, 1, 2)["name"], "Unknown")

    def test_missing_region_and_country_become_empty(self):
        place = tc_net._place("Oslo", None, None, 59.9, 10.7)
        self.assertEqual((place["region"], place["cc"]), ("", ""))


class IpParserTests(unittest.TestCase):
    def test_ipwho(self):
        ok = {"success": True, "city": "Leeds", "region": "England", "country_code": "GB", "latitude": 53.8, "longitude": -1.55}
        self.assertEqual(tc_net._ipwho(ok)["name"], "Leeds")
        self.assertIsNone(tc_net._ipwho({"success": False, "message": "limit"}))

    def test_geojs(self):
        ok = {"city": "Leeds", "region": "England", "country_code": "GB", "latitude": "53.8", "longitude": "-1.55"}
        place = tc_net._geojs(ok)
        self.assertEqual((place["name"], place["lat"], place["lon"]), ("Leeds", 53.8, -1.55))

    def test_ipapi(self):
        ok = {"status": "success", "city": "Leeds", "regionName": "England", "countryCode": "GB", "lat": 53.8, "lon": -1.55}
        place = tc_net._ipapi(ok)
        self.assertEqual((place["region"], place["cc"]), ("England", "GB"))
        self.assertIsNone(tc_net._ipapi({"status": "fail"}))

    def test_service_table_shape(self):
        for host, tls, path, parse in tc_net._IP_SERVICES:
            self.assertTrue(path.startswith("/"), host)
            self.assertIsInstance(tls, bool)
            self.assertTrue(callable(parse))


class ConnectTests(unittest.TestCase):
    def setUp(self):
        self.badge = support.install_firmware()
        self.wlan = mock.Mock()
        self.wlan.isconnected.return_value = False
        self.wlan.status.return_value = 1
        self.network = types.SimpleNamespace(STA_IF=0, WLAN=mock.Mock(return_value=self.wlan))
        self.secrets = types.SimpleNamespace(WIFI_SSID="test network", WIFI_PASSWORD="test password")
        patcher = mock.patch.dict(sys.modules, {"network": self.network, "secrets": self.secrets})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_connects_without_calling_the_firmware_wifi_helper(self):
        self.wlan.isconnected.side_effect = [False, False, True]
        with mock.patch.object(sys.modules["wifi"], "connect", side_effect=AssertionError("firmware helper called")):
            self.assertEqual(drive(tc_net.connect()), (None, 1))
        self.wlan.connect.assert_called_once_with("test network", "test password")
        self.wlan.active.assert_called_once_with(True)

    def test_reuses_an_existing_connection(self):
        self.wlan.isconnected.return_value = True
        self.assertEqual(drive(tc_net.connect()), (None, 0))
        self.wlan.connect.assert_not_called()

    def test_signal_bars_use_live_rssi_without_starting_wifi(self):
        self.assertEqual(tc_net.signal_bars(), 0)
        self.wlan.status.assert_not_called()
        self.wlan.isconnected.return_value = True
        for rssi, bars in ((-55, 3), (-56, 2), (-70, 2), (-71, 1)):
            self.wlan.status.return_value = rssi
            self.assertEqual(tc_net.signal_bars(), bars)
            self.wlan.status.assert_called_with("rssi")
        self.wlan.isconnected.return_value = False
        self.assertEqual(tc_net.signal_bars(), 0)
        self.wlan.active.assert_not_called()
        self.wlan.connect.assert_not_called()

    def test_signal_read_error_is_reported_without_breaking_the_header(self):
        self.wlan.isconnected.return_value = True
        self.wlan.status.side_effect = OSError("link lost")
        with mock.patch("builtins.print") as report:
            self.assertEqual(tc_net.signal_bars(), 0)
        report.assert_called_once()

    def test_unreachable_access_point_reports_failure_and_can_retry(self):
        self.wlan.status.return_value = -2
        for _ in range(2):
            with self.assertRaisesRegex(tc_net.NetError, "Wi-Fi network not found"):
                drive(tc_net.connect())
        self.assertEqual(self.wlan.connect.call_count, 2)
        self.assertEqual(self.wlan.active.call_args_list, [mock.call(True), mock.call(False)] * 2)

    def test_connection_timeout(self):
        gen = tc_net.connect()
        next(gen)
        self.badge.ticks += 15000
        with self.assertRaisesRegex(tc_net.NetError, "Wi-Fi connection timed out"):
            next(gen)
        self.wlan.active.assert_called_with(False)

    def test_missing_credentials_are_reported(self):
        self.secrets.WIFI_SSID = ""
        with self.assertRaisesRegex(tc_net.NetError, "Wi-Fi details"):
            drive(tc_net.connect())
        self.wlan.connect.assert_not_called()
        self.wlan.active.assert_called_with(False)

    def test_cancelling_a_pending_connection_deactivates_it(self):
        gen = tc_net.connect()
        next(gen)
        gen.close()
        self.wlan.active.assert_called_with(False)


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self.body = body
        self.closed = False

    def json(self):
        return self.body

    def close(self):
        self.closed = True


class GetJsonRequestsTests(unittest.TestCase):
    """The path used when the firmware has no non-blocking `fetch` module."""

    def run_get(self, response, tls=True):
        requests = types.ModuleType("requests")
        requests.get = mock.Mock(return_value=response)
        with mock.patch.object(tc_net, "fetch", None), mock.patch.dict(sys.modules, {"requests": requests}):
            result = drive(tc_net.get_json("example.test", "/x?y=1", tls))
        return result, requests.get

    def test_returns_the_decoded_body_and_closes(self):
        response = FakeResponse(200, {"ok": 1})
        (value, frames), get = self.run_get(response)
        self.assertEqual(value, {"ok": 1})
        self.assertEqual(frames, 1)  # one frame to draw before the blocking call
        self.assertTrue(response.closed)
        get.assert_called_once_with("https://example.test/x?y=1")

    def test_plain_http(self):
        _, get = self.run_get(FakeResponse(200, {}), tls=False)
        get.assert_called_once_with("http://example.test/x?y=1")

    def test_bad_status_raises_and_still_closes(self):
        response = FakeResponse(503, None)
        with self.assertRaisesRegex(tc_net.NetError, "HTTP 503"):
            self.run_get(response)
        self.assertTrue(response.closed)


class FakeFetchModule:
    """Mimics firmware `fetch.AsyncFetch`, which is polled with update()."""

    class AsyncFetch:
        DONE = "done"
        ERROR = "error"
        PENDING = "pending"
        script = []  # what successive update() calls return
        status = 200
        instances = []

        def __init__(self, host, use_tls=True):
            self.host = host
            self.use_tls = use_tls
            self.pending = list(type(self).script)
            self.http_status = type(self).status
            self.reset_called = False
            type(self).instances.append(self)

        def on_error(self, handler):
            self.handler = handler

        def fetch(self, path):
            self.path = path

        def update(self):
            return self.pending.pop(0)

        def to_json(self):
            return {"via": "fetch"}

        def reset(self):
            self.reset_called = True


class GetJsonFetchTests(unittest.TestCase):
    def setUp(self):
        self.A = FakeFetchModule.AsyncFetch
        self.A.instances = []
        patch = mock.patch.object(tc_net, "fetch", FakeFetchModule)
        patch.start()
        self.addCleanup(patch.stop)

    def get(self, script, status=200):
        self.A.script = list(script)
        self.A.status = status
        return tc_net.get_json("example.test", "/p", True)

    def test_polls_until_done(self):
        value, frames = drive(self.get([self.A.PENDING, self.A.PENDING, self.A.DONE]))
        self.assertEqual(value, {"via": "fetch"})
        self.assertEqual(frames, 2)
        instance = self.A.instances[0]
        self.assertEqual((instance.host, instance.path, instance.use_tls), ("example.test", "/p", True))
        self.assertTrue(instance.reset_called)

    def test_error_status_raises_and_resets(self):
        with self.assertRaisesRegex(tc_net.NetError, "HTTP 404"):
            drive(self.get([self.A.ERROR], status=404))
        self.assertTrue(self.A.instances[0].reset_called)

    def test_closing_early_still_resets(self):
        gen = self.get([self.A.PENDING] * 3)
        next(gen)
        gen.close()
        self.assertTrue(self.A.instances[0].reset_called)


class LocateTests(unittest.TestCase):
    GOOD = {"success": True, "city": "Leeds", "region": "England", "country_code": "GB", "latitude": 53.8, "longitude": -1.55}

    def locate(self, replies):
        calls = []
        with mock.patch.object(tc_net, "get_json", fake_get_json(replies, calls)):
            result = drive(tc_net.locate())[0]
        return result, calls

    def test_uses_the_first_service_that_answers(self):
        place, calls = self.locate({"ipwho.is": self.GOOD})
        self.assertEqual(place["name"], "Leeds")
        self.assertEqual([c[0] for c in calls], ["ipwho.is"])

    def test_falls_through_errors_and_refusals(self):
        replies = {
            "ipwho.is": tc_net.NetError("HTTP 429"),
            "get.geojs.io": {"unexpected": "shape"},
            "ip-api.com": {"status": "success", "city": "Leeds", "regionName": "England", "countryCode": "GB", "lat": 53.8, "lon": -1.55},
        }
        place, calls = self.locate(replies)
        self.assertEqual(place["cc"], "GB")
        self.assertEqual([c[0] for c in calls], ["ipwho.is", "get.geojs.io", "ip-api.com"])
        self.assertFalse(calls[2][2])  # ip-api.com only speaks plain http

    def test_a_service_that_declines_is_skipped(self):
        place, calls = self.locate({"ipwho.is": {"success": False}, "get.geojs.io": {
            "city": "Leeds", "region": "England", "country_code": "GB", "latitude": "53.8", "longitude": "-1.55"}})
        self.assertEqual(place["name"], "Leeds")
        self.assertEqual(len(calls), 2)

    def test_raises_when_every_service_fails(self):
        replies = {host: OSError("down") for host, _, _, _ in tc_net._IP_SERVICES}
        with mock.patch.object(tc_net, "get_json", fake_get_json(replies)):
            with self.assertRaisesRegex(tc_net.NetError, "Could not find your location"):
                drive(tc_net.locate())


class GeocodeTests(unittest.TestCase):
    def test_finds_a_place(self):
        reply = {"results": [{"name": "Zürich", "admin1": "Zürich", "country_code": "CH", "latitude": 47.37, "longitude": 8.54}]}
        calls = []
        with mock.patch.object(tc_net, "get_json", fake_get_json({tc_net.GEOCODE_HOST: reply}, calls)):
            place = drive(tc_net.geocode("Zürich, Switzerland"))[0]
        self.assertEqual((place["name"], place["cc"]), ("Zurich", "CH"))
        host, path, tls = calls[0]
        self.assertTrue(tls)
        query = parse_qs(urlsplit(path).query)
        self.assertEqual(query["name"], ["Zürich, Switzerland"])  # round-trips through the percent-encoding
        self.assertEqual(query["count"], ["1"])

    def test_unknown_place(self):
        for reply in ({}, {"results": []}):
            with mock.patch.object(tc_net, "get_json", fake_get_json({tc_net.GEOCODE_HOST: reply})):
                with self.assertRaisesRegex(tc_net.NetError, "Unknown place: Atlantis"):
                    drive(tc_net.geocode("Atlantis"))


class ForecastTests(unittest.TestCase):
    def request(self, reply=None):
        calls = []
        reply = reply if reply is not None else fixtures.forecast()
        with mock.patch.object(tc_net, "get_json", fake_get_json({tc_net.FORECAST_HOST: reply}, calls)):
            data = drive(tc_net.forecast(51.5074, -0.1278))[0]
        return data, calls[0]

    def test_returns_the_reply(self):
        data, _ = self.request()
        self.assertIn("current", data)

    def test_asks_for_the_right_place_and_window(self):
        _, (host, path, tls) = self.request()
        self.assertEqual((host, tls), (tc_net.FORECAST_HOST, True))
        query = parse_qs(urlsplit(path).query)
        self.assertEqual(query["latitude"], ["51.5074"])
        self.assertEqual(query["longitude"], ["-0.1278"])
        self.assertEqual(query["forecast_days"], ["7"])
        self.assertEqual(query["forecast_hours"], ["24"])
        self.assertEqual(query["timezone"], ["auto"])

    def test_requests_exactly_the_fields_the_model_reads(self):
        sample = fixtures.forecast()
        _, (_, path, _) = self.request()
        query = parse_qs(urlsplit(path).query)
        for block in ("current", "hourly", "daily"):
            asked = set(query[block][0].split(","))
            have = set(sample[block]) - {"time"}
            self.assertEqual(asked, have, block)

    def test_rejects_a_reply_without_current_conditions(self):
        with self.assertRaisesRegex(tc_net.NetError, "Bad forecast reply"):
            self.request({"error": True, "reason": "bad"})


if __name__ == "__main__":
    unittest.main()
