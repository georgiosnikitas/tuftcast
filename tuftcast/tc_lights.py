"""Soft, bounded four-light patterns for the current weather."""

import math

import tc_data as td

TAU = 2 * math.pi
PEAK = 0.24
OFF = (0.0, 0.0, 0.0, 0.0)


def _wave(t, period):
    return (1 - math.cos(TAU * (t % period) / period)) / 2


def weather(kind, t):
    if kind == td.CLEAR:
        return (0.15,) * 4
    if kind == td.PARTLY:
        return (0.09 + 0.08 * _wave(t, 6000),) * 4
    if kind == td.CLOUDY:
        return (0.07,) * 4
    if kind == td.FOG:
        return (0.04 + 0.06 * _wave(t, 10000),) * 4
    if kind in (td.DRIZZLE, td.RAIN):
        period = 5600 if kind == td.DRIZZLE else 3000
        low, strength = (0.035, 0.10) if kind == td.DRIZZLE else (0.04, 0.15)
        return tuple(low + strength * _wave(t - i * period / 4, period) ** 3 for i in range(4))
    if kind == td.SNOW:
        return tuple(0.025 + 0.13 * _wave(t + offset, period) ** 5
                     for offset, period in ((0, 5200), (1300, 6300), (3100, 7100), (900, 8100)))
    if kind == td.STORM:
        phase = t % 6000
        pulse = max(_wave(phase, 1200) if phase < 1200 else 0,
                    _wave(phase - 1500, 1200) if 1500 <= phase < 2700 else 0)
        return (0.04 + (PEAK - 0.04) * pulse,) * 4
    raise ValueError("Unknown weather kind: %s" % kind)
