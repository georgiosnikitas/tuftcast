# tufycast settings: edit this file on the badge's disk (double-tap RESET).

# Starting units: "metric" (C, km/h, mm, hPa) or "imperial" (F, mph, in, inHg).
# Button A flips between them on the badge and remembers the choice.
UNITS = "metric"

# True for a 24 hour clock, False for 12 hour with am/pm.
CLOCK_24H = True

# Refresh by itself every N minutes (0 = only when you press B).
REFRESH_MINUTES = 30

# Extra places for button C to cycle through after the automatic, IP based
# location. Anything the Open-Meteo geocoder understands will work, and a
# country or region helps with ambiguous names ("Paris, France").
PLACES = [
    "London",
    "New York",
    "Tokyo",
    "Sydney",
]
