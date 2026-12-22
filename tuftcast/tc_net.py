"""Networking for tuftcast: IP location, geocoding and the Open-Meteo forecast.

Every request is a generator, so the UI keeps animating while the badge waits
for the network. Drive one with `next()` once per frame, or compose them with
`yield from`.
"""

try:
    import fetch
except ImportError:  # older firmware without the non-blocking fetch module
    fetch = None

GEOCODE_HOST = "geocoding-api.open-meteo.com"
FORECAST_HOST = "api.open-meteo.com"
WIFI_TIMEOUT_MS = 15000


class NetError(Exception):
    pass


def signal_bars():
    """Return 0-3 bars for the station's current signal, without starting Wi-Fi."""
    import network

    wlan = network.WLAN(network.STA_IF)
    if not wlan.isconnected():
        return 0
    try:
        rssi = wlan.status("rssi")
    except OSError as err:
        print("Can't read Wi-Fi signal:", err)
        return 0
    if rssi >= -55:
        return 3
    if rssi >= -70:
        return 2
    return 1


def connect():
    """Connect without the firmware Wi-Fi helper's fatal error screen."""
    import network

    wlan = network.WLAN(network.STA_IF)
    connected = False
    try:
        wlan.active(True)
        if wlan.isconnected():
            connected = True
            return
        try:
            import secrets
        except ImportError:
            raise NetError("Set Wi-Fi details in secrets.py")
        ssid = getattr(secrets, "WIFI_SSID", "")
        password = getattr(secrets, "WIFI_PASSWORD", None)
        if not ssid or password is None:
            raise NetError("Set Wi-Fi details in secrets.py")
        wlan.connect(ssid, password)
        started = badge.ticks
        while not wlan.isconnected():
            status = wlan.status()
            if status < 0:
                details = {
                    -3: "Incorrect Wi-Fi password",
                    -2: "Wi-Fi network not found",
                    -1: "Wi-Fi connection failed",
                }
                raise NetError(details.get(status, "Wi-Fi connection failed (%s)" % status))
            if badge.ticks - started >= WIFI_TIMEOUT_MS:
                raise NetError("Wi-Fi connection timed out")
            yield
        connected = True
    finally:
        if not connected:
            wlan.active(False)


def get_json(host, path, tls=True):
    """Generator: GET https://host/path and return the decoded JSON."""
    if fetch is None:
        yield  # give the UI one frame to draw before the blocking call
        import requests

        r = requests.get(("https://" if tls else "http://") + host + path)
        try:
            if r.status_code != 200:
                raise NetError("HTTP %d" % r.status_code)
            return r.json()
        finally:
            r.close()

    f = fetch.AsyncFetch(host, use_tls=tls)
    f.on_error(lambda _f: True)  # report bad statuses ourselves
    f.fetch(path)
    try:
        while True:
            status = f.update()
            if status == fetch.AsyncFetch.DONE:
                return f.to_json()
            if status == fetch.AsyncFetch.ERROR:
                raise NetError("HTTP %s" % f.http_status)
            yield
    finally:
        f.reset()


def quote(text):
    out = ""
    for b in text.encode():
        c = chr(b)
        if b < 128 and (c.isalpha() or c.isdigit() or c in "-_.~"):
            out += c
        else:
            out += "%%%02X" % b
    return out


# (plain ASCII, accented letters that fold to it): Latin-1, Latin Extended-A and the Romanian comma letters
_FOLDS = (
    ("A", "ÀÁÂÃÄÅĀĂĄ"), ("a", "àáâãäåāăą"),
    ("C", "ÇĆĈĊČ"), ("c", "çćĉċč"),
    ("D", "ÐĎĐ"), ("d", "ðďđ"),
    ("E", "ÈÉÊËĒĔĖĘĚ"), ("e", "èéêëēĕėęě"),
    ("G", "ĜĞĠĢ"), ("g", "ĝğġģ"),
    ("H", "ĤĦ"), ("h", "ĥħ"),
    ("I", "ÌÍÎÏĨĪĬĮİ"), ("i", "ìíîïĩīĭįı"),
    ("J", "Ĵ"), ("j", "ĵ"),
    ("K", "Ķ"), ("k", "ķ"),
    ("L", "ĹĻĽĿŁ"), ("l", "ĺļľŀł"),
    ("N", "ÑŃŅŇ"), ("n", "ñńņň"),
    ("O", "ÒÓÔÕÖØŌŎŐ"), ("o", "òóôõöøōŏő"),
    ("R", "ŔŖŘ"), ("r", "ŕŗř"),
    ("S", "ŚŜŞŠȘ"), ("s", "śŝşšș"),
    ("T", "ŢŤŦȚ"), ("t", "ţťŧț"),
    ("U", "ÙÚÛÜŨŪŬŮŰŲ"), ("u", "ùúûüũūŭůűų"),
    ("W", "Ŵ"), ("w", "ŵ"),
    ("Y", "ÝŶŸ"), ("y", "ýÿŷ"),
    ("Z", "ŹŻŽ"), ("z", "źżž"),
    ("AE", "Æ"), ("ae", "æ"),
    ("OE", "Œ"), ("oe", "œ"),
    ("Th", "Þ"), ("th", "þ"),
    ("ss", "ß"),
)
_FOLD = {}
for _plain, _accented in _FOLDS:
    for _c in _accented:
        _FOLD[_c] = _plain


def clean(text):
    """Fold accents to plain ASCII so every glyph exists in the badge fonts.
    Letters with no ASCII form (other scripts) are dropped."""
    out = ""
    for c in str(text or ""):
        if ord(c) < 128:
            out += c
        else:
            out += _FOLD.get(c, "")
    return out.strip()


def _place(name, region, cc, lat, lon):
    return {
        "name": clean(name) or clean(region) or "Unknown",
        "region": clean(region),
        "cc": clean(cc).upper(),
        "lat": round(float(lat), 4),
        "lon": round(float(lon), 4),
    }


def _ipwho(d):
    if d.get("success"):
        return _place(d["city"], d.get("region"), d.get("country_code"), d["latitude"], d["longitude"])


def _geojs(d):
    return _place(d["city"], d.get("region"), d.get("country_code"), d["latitude"], d["longitude"])


def _ipapi(d):
    if d.get("status") == "success":
        return _place(d["city"], d.get("regionName"), d.get("countryCode"), d["lat"], d["lon"])


# Free, key-less IP geolocation services, tried in order
_IP_SERVICES = (
    ("ipwho.is", True, "/?fields=success,city,region,country_code,latitude,longitude", _ipwho),
    ("get.geojs.io", True, "/v1/ip/geo.json", _geojs),
    ("ip-api.com", False, "/json/?fields=status,city,regionName,countryCode,lat,lon", _ipapi),
)


def locate():
    """Generator: approximate position of this network from its public IP."""
    for host, tls, path, parse in _IP_SERVICES:
        try:
            place = parse((yield from get_json(host, path, tls)))
            if place:
                return place
        except Exception:  # noqa: BLE001 - try the next service
            pass
    raise NetError("Could not find your location")


def geocode(query):
    """Generator: look a place name up."""
    path = "/v1/search?name=%s&count=1&language=en&format=json" % quote(query)
    results = (yield from get_json(GEOCODE_HOST, path)).get("results")
    if not results:
        raise NetError("Unknown place: " + query)
    r = results[0]
    return _place(r["name"], r.get("admin1"), r.get("country_code"), r["latitude"], r["longitude"])


def forecast(lat, lon):
    """Generator: current conditions, next 24 hours and 7 days, in metric units."""
    path = (
        "/v1/forecast?latitude={:.4f}&longitude={:.4f}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,"
        "precipitation,weather_code,cloud_cover,pressure_msl,wind_speed_10m,"
        "wind_direction_10m,wind_gusts_10m,uv_index"
        "&hourly=temperature_2m,precipitation_probability,weather_code,is_day,"
        "wind_speed_10m,relative_humidity_2m,pressure_msl,cloud_cover,uv_index"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,"
        "uv_index_max,precipitation_sum,precipitation_probability_max,wind_speed_10m_max"
        "&timezone=auto&forecast_days=7&forecast_hours=24"
    ).format(lat, lon)
    data = yield from get_json(FORECAST_HOST, path)
    if "current" not in data:
        raise NetError("Bad forecast reply")
    return data
