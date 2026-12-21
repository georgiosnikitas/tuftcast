"""A small hand-built reply in the shape Open-Meteo returns (no network needed)."""

import copy
import datetime

START = datetime.datetime(2026, 12, 21, 19, 0)  # a Monday evening, after sunset
PLACE = {"name": "Testville", "region": "Testshire", "cc": "TS", "lat": 51.5, "lon": -0.12}


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M")


def forecast(current=None, hourly=None, daily=None):
    """A complete 'mild and dry' forecast. Pass dicts to override fields of each block."""
    hours = [START + datetime.timedelta(hours=i) for i in range(24)]
    days = [START.replace(hour=0) + datetime.timedelta(days=i) for i in range(7)]

    raw = {
        "timezone": "Europe/London",
        "timezone_abbreviation": "GMT",
        "elevation": 11.0,
        "current": {
            "time": _iso(START),
            "temperature_2m": 12.4,
            "relative_humidity_2m": 71,
            "apparent_temperature": 10.9,
            "is_day": 0,
            "precipitation": 0.0,
            "weather_code": 2,
            "cloud_cover": 40,
            "pressure_msl": 1016.2,
            "wind_speed_10m": 11.5,
            "wind_direction_10m": 250,
            "wind_gusts_10m": 22.0,
            "uv_index": 0.0,
        },
        "hourly": {
            "time": [_iso(h) for h in hours],
            "temperature_2m": [12.0 - i * 0.2 for i in range(24)],
            "precipitation_probability": [0] * 24,
            "weather_code": [2] * 24,
            "is_day": [1 if 8 <= h.hour < 16 else 0 for h in hours],
            "wind_speed_10m": [10.0 + i * 0.5 for i in range(24)],
            "relative_humidity_2m": [70] * 24,
            "pressure_msl": [1016.0 + i * 0.1 for i in range(24)],
            "cloud_cover": [40] * 24,
            "uv_index": [0.0 if not 8 <= h.hour < 16 else 2.0 for h in hours],
        },
        "daily": {
            "time": [d.strftime("%Y-%m-%d") for d in days],
            "weather_code": [2, 3, 61, 3, 0, 1, 2],
            "temperature_2m_max": [13.0, 11.0, 9.5, 10.0, 12.0, 13.5, 12.5],
            "temperature_2m_min": [6.0, 5.0, 4.0, 3.5, 4.0, 6.0, 5.5],
            "sunrise": [_iso(d.replace(hour=7, minute=58)) for d in days],
            "sunset": [_iso(d.replace(hour=15, minute=53)) for d in days],
            "uv_index_max": [0.9, 0.8, 0.5, 0.7, 1.1, 1.0, 0.9],
            "precipitation_sum": [0.0, 0.2, 4.6, 0.0, 0.0, 0.0, 0.1],
            "precipitation_probability_max": [5, 20, 85, 10, 0, 5, 15],
            "wind_speed_10m_max": [20.0, 25.0, 31.0, 18.0, 15.0, 16.0, 19.0],
        },
    }
    for key, over in (("current", current), ("hourly", hourly), ("daily", daily)):
        if over:
            raw[key].update(over)
    return raw


def without(raw, *hourly_keys, daily_keys=()):
    """A copy of a reply with some fields removed, like a saved copy from an older version."""
    raw = copy.deepcopy(raw)
    for key in hourly_keys:
        del raw["hourly"][key]
    for key in daily_keys:
        del raw["daily"][key]
    return raw
