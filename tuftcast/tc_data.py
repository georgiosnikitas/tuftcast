"""Weather model for tuftcast: parses an Open-Meteo reply and formats values."""

import math

DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
FULL_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")

CLEAR, PARTLY, CLOUDY, FOG, DRIZZLE, RAIN, SNOW, STORM = range(8)

# WMO weather interpretation codes -> (description, kind of weather)
_CODES = {
    0: ("Clear sky", CLEAR),
    1: ("Mainly clear", CLEAR),
    2: ("Partly cloudy", PARTLY),
    3: ("Overcast", CLOUDY),
    45: ("Fog", FOG),
    48: ("Rime fog", FOG),
    51: ("Light drizzle", DRIZZLE),
    53: ("Drizzle", DRIZZLE),
    55: ("Heavy drizzle", DRIZZLE),
    56: ("Freezing drizzle", DRIZZLE),
    57: ("Freezing drizzle", DRIZZLE),
    61: ("Light rain", RAIN),
    63: ("Rain", RAIN),
    65: ("Heavy rain", RAIN),
    66: ("Freezing rain", RAIN),
    67: ("Freezing rain", RAIN),
    71: ("Light snow", SNOW),
    73: ("Snow", SNOW),
    75: ("Heavy snow", SNOW),
    77: ("Snow grains", SNOW),
    80: ("Light showers", RAIN),
    81: ("Showers", RAIN),
    82: ("Violent showers", RAIN),
    85: ("Snow showers", SNOW),
    86: ("Heavy snow showers", SNOW),
    95: ("Thunderstorm", STORM),
    96: ("Storm with hail", STORM),
    99: ("Storm with hail", STORM),
}


def describe(code):
    """Returns (description, kind) for a WMO weather code."""
    return _CODES.get(code, ("Unknown", CLOUDY))


def _num(v, default=0):
    return default if v is None else v


def _series(block, key, n, default=0):
    """A list of n numbers, or n defaults when a saved copy predates the field."""
    v = block.get(key)
    if not v or len(v) != n:
        return [default] * n
    return [_num(x, default) for x in v]


def _minutes(iso):
    # "2026-12-21T19:15" -> minutes after midnight, or None
    if not iso or len(iso) < 16:
        return None
    return int(iso[11:13]) * 60 + int(iso[14:16])


def _date(iso):
    return int(iso[0:4]), int(iso[5:7]), int(iso[8:10])


def weekday(y, m, d):
    """0 = Monday."""
    t = (0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4)
    if m < 3:
        y -= 1
    return ((y + y // 4 - y // 100 + y // 400 + t[m - 1] + d) % 7 + 6) % 7


def moon_phase(y, m, d):
    """0..1 through the lunar cycle: 0 new, 0.25 first quarter, 0.5 full."""
    a = (14 - m) // 12
    yy = y + 4800 - a
    mm = m + 12 * a - 3
    jdn = d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - yy // 100 + yy // 400 - 32045
    # 2000-01-06 18:14 UTC was a new moon; jdn counts from the noon before
    return ((jdn - 2451550.26) / 29.530588853) % 1.0


_PHASE_NAMES = (
    "New moon", "Waxing crescent", "First quarter", "Waxing gibbous",
    "Full moon", "Waning gibbous", "Last quarter", "Waning crescent",
)


def moon_name(phase):
    return _PHASE_NAMES[int(phase * 8 + 0.5) % 8]


def moon_illumination(phase):
    return (1 - math.cos(phase * 2 * math.pi)) / 2


def uv_label(uv):
    if uv < 3:
        return "Low"
    if uv < 6:
        return "Moderate"
    if uv < 8:
        return "High"
    if uv < 11:
        return "Very high"
    return "Extreme"


def compass(deg):
    return COMPASS[int((deg % 360) / 22.5 + 0.5) % 16]


class Weather:
    """One forecast. Values stay metric, the format helpers below convert."""

    def __init__(self, raw, place):
        self.raw = raw
        self.place = place

        c = raw["current"]
        self.clock = _minutes(c["time"])
        self.date = _date(c["time"])
        self.temp = _num(c["temperature_2m"])
        self.feels = _num(c["apparent_temperature"], self.temp)
        self.humidity = _num(c["relative_humidity_2m"])
        self.precip = _num(c["precipitation"])
        self.cloud = _num(c["cloud_cover"])
        self.pressure = _num(c["pressure_msl"], 1013)
        self.wind = _num(c["wind_speed_10m"])
        self.wind_dir = _num(c["wind_direction_10m"])
        self.gust = _num(c["wind_gusts_10m"])
        self.uv = _num(c["uv_index"])
        self.is_day = bool(c["is_day"])
        self.code = _num(c["weather_code"])
        self.label, self.kind = describe(self.code)

        h = raw["hourly"]
        self.h_hour = [_minutes(t) // 60 for t in h["time"]]
        self.h_temp = [_num(v) for v in h["temperature_2m"]]
        self.h_pop = [_num(v) for v in h["precipitation_probability"]]
        self.h_code = [_num(v) for v in h["weather_code"]]
        self.h_day = [bool(v) for v in h["is_day"]]
        n = len(self.h_hour)
        self.h_wind = _series(h, "wind_speed_10m", n)
        self.h_hum = _series(h, "relative_humidity_2m", n)
        self.h_press = _series(h, "pressure_msl", n, self.pressure)
        self.h_cloud = _series(h, "cloud_cover", n)
        self.h_uv = _series(h, "uv_index", n)

        d = raw["daily"]
        self.d_date = [_date(t) for t in d["time"]]
        self.d_code = [_num(v) for v in d["weather_code"]]
        self.d_max = [_num(v) for v in d["temperature_2m_max"]]
        self.d_min = [_num(v) for v in d["temperature_2m_min"]]
        self.d_rise = [_minutes(t) for t in d["sunrise"]]
        self.d_set = [_minutes(t) for t in d["sunset"]]
        self.d_uv = [_num(v) for v in d["uv_index_max"]]
        self.d_rain = [_num(v) for v in d["precipitation_sum"]]
        self.d_pop = [_num(v) for v in d["precipitation_probability_max"]]
        self.d_wind = _series(d, "wind_speed_10m_max", len(self.d_date))

        self.timezone = raw.get("timezone_abbreviation") or raw.get("timezone") or ""
        self.elevation = raw.get("elevation")
        self.moon = moon_phase(*self.date)

    def short_day(self, i):
        return "Today" if i == 0 else DAYS[weekday(*self.d_date[i])]

    def long_day(self, i):
        if i == 0:
            return "Today"
        if i == 1:
            return "Tomorrow"
        return FULL_DAYS[weekday(*self.d_date[i])]

    def date_text(self, i):
        y, m, d = self.d_date[i]
        return "%s %d %s" % (DAYS[weekday(y, m, d)], d, MONTHS[m - 1])

    def moon_on(self, i):
        return self.moon if i == 0 else moon_phase(*self.d_date[i])


# ---------------------------------------------------------------- formatting

def temp(c, imperial):
    """Whole degrees as an int, converted if needed."""
    return int(round(c * 9 / 5 + 32 if imperial else c))


def temp_unit(imperial):
    return "F" if imperial else "C"


def speed(kmh, imperial):
    return int(round(kmh * 0.621371 if imperial else kmh))


def speed_unit(imperial):
    return "mph" if imperial else "km/h"


def rain(mm, imperial):
    if imperial:
        return "%.2f" % (mm / 25.4)
    return "%.1f" % mm


def rain_unit(imperial):
    return "in" if imperial else "mm"


def pressure(hpa, imperial):
    if imperial:
        return "%.2f" % (hpa * 0.02953)
    return str(int(round(hpa)))


def pressure_unit(imperial):
    return "inHg" if imperial else "hPa"


def clock(minutes, h24):
    minutes = int(minutes) % 1440
    h, m = divmod(minutes, 60)
    if h24:
        return "%02d:%02d" % (h, m)
    return "%d:%02d %s" % (h % 12 or 12, m, "PM" if h >= 12 else "AM")


def duration(minutes):
    minutes = int(minutes)
    return "%dh %02dm" % (minutes // 60, minutes % 60)


def hour_text(h, h24):
    return "%02d:00" % h if h24 else "%d %s" % (h % 12 or 12, "PM" if h >= 12 else "AM")


# ------------------------------------------------------------------ insights

_WET_NAMES = {DRIZZLE: "Drizzle", RAIN: "Rain", SNOW: "Snow", STORM: "Storms"}


def _wet(code):
    kind = describe(code)[1]
    return kind if kind in _WET_NAMES else None


def outlook(wx, h24):
    """(headline, advice, tone) summing up the next 24 hours in plain words."""
    n = len(wx.h_code)
    kinds = [_wet(c) for c in wx.h_code]
    wet = _wet(wx.code)

    if wet is not None:
        dry_at = None
        for i in range(1, n):
            if kinds[i] is None:
                dry_at = i
                break
        if dry_at is None:
            head = "Wet for the next %d hours" % n
        else:
            head = "Dry again from " + hour_text(wx.h_hour[dry_at], h24)
    else:
        first = None
        for i in range(1, n):
            if kinds[i] is not None and wx.h_pop[i] >= 30:
                first = i
                break
        peak = max(wx.h_pop)
        if first is not None:
            wet = kinds[first]
            head = "%s from %s" % (_WET_NAMES[wet], hour_text(wx.h_hour[first], h24))
        elif peak >= 50:
            wet = RAIN
            head = "%d%% chance of rain around %s" % (peak, hour_text(wx.h_hour[wx.h_pop.index(peak)], h24))
        else:
            head = "Dry for the next %d hours" % n
    if wet is not None and STORM in kinds:
        wet = STORM

    feels = wx.feels
    if wet == STORM:
        return head, "Storms about, best stay indoors", "storm"
    if wet == SNOW:
        return head, "Snow ahead, wrap up warm", "snow"
    if wet is not None:
        return head, "Take an umbrella or a rain jacket", "rain"
    if wx.wind >= 45 or wx.gust >= 70:
        return head, "Blustery, hold on to your hat", "wind"
    if feels <= 0:
        return head, "Freezing out, wrap up warm", "cold"
    if feels <= 8:
        return head, "Chilly, wear a warm coat", "cold"
    if feels <= 15:
        return head, "A light jacket will do", "cold"
    if feels >= 32:
        return head, "Very hot, stay cool and hydrated", "hot"
    if feels >= 27:
        return head, "Warm, light clothes are best", "hot"
    if wx.is_day and wx.d_uv[0] >= 6:
        return head, "Strong sun, wear sunscreen", "sun"
    return head, "Lovely out, enjoy it", "calm"


def trend(vals, flat):
    """'Rising', 'Falling' or 'Steady': now compared with six hours ahead."""
    j = 6 if len(vals) > 6 else len(vals) - 1
    d = vals[j] - vals[0]
    return "Rising" if d >= flat else ("Falling" if d <= -flat else "Steady")
