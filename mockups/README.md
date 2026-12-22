# Mockups

Every screen view of tuftcast, 640×480 (the badge's 320×240 at 2×), including the extra views on each of its six navigation pages.

![Overview of the six navigation pages](overview.png)

## What these are

The pictures are rendered from the app's real code (`tuftcast/__init__.py`, `tc_pages.py`, `tc_art.py`) running against a desktop stand-in for the badge's drawing API, with a made-up forecast: Berlin, Friday 26 June 2026, 15:00, partly cloudy, 23°, rain coming in the evening. The numbers are sample data, not a real forecast.

They are **not photos of the badge**. Shapes, gradients and layout are what the code draws, but the font rasteriser and the vignette are approximations, so on the device text may sit a pixel or two differently. They were rendered with Mona Sans Medium.

## Screens

Files are named by screen number, then a letter for each view that **UP** steps through (`a` is the main view).

| Screen | File | |
|---|---|---|
| Start-up | [00a-loading](screens/00a-loading.png) | Shown while the first forecast loads |
| | [00b-no-connection](screens/00b-no-connection.png) | Shown when there is no data at all |
| **1 Now** | [01a-now](screens/01a-now.png) | |
| | [01b-now-outlook](screens/01b-now-outlook.png) | UP: the next 24 hours in a sentence |
| **2 Hourly** | [02a-hourly-temperature](screens/02a-hourly-temperature.png) | |
| | [02b-hourly-rain-chance](screens/02b-hourly-rain-chance.png) | UP |
| **3 Week** | [03a-week-overview](screens/03a-week-overview.png) | |
| | [03b-week-today](screens/03b-week-today.png) … [03h-week-thursday](screens/03h-week-thursday.png) | UP: a card for each day |
| **4 Details** | [04a-details-overview](screens/04a-details-overview.png) | |
| | [04b-details-wind](screens/04b-details-wind.png), [humidity](screens/04c-details-humidity.png), [uv-index](screens/04d-details-uv-index.png), [pressure](screens/04e-details-pressure.png), [clouds](screens/04f-details-clouds.png), [rain-chance](screens/04g-details-rain-chance.png) | UP: a chart for each measurement |
| **5 Sun & Moon** | [05a-sun-moon-today](screens/05a-sun-moon-today.png) | |
| | [05b-sun-moon-tomorrow](screens/05b-sun-moon-tomorrow.png) … [05g-sun-moon-thursday](screens/05g-sun-moon-thursday.png) | UP: day by day |
| **6 Location** | [06a-location](screens/06a-location.png) | |
| | [06b-location-weather-lights](screens/06b-location-weather-lights.png) | UP: turn ambient weather lights on or off |
| | [06c-location-buttons](screens/06c-location-buttons.png) | UP again: what each button does |
| | [06d-location-buy-me-a-coffee](screens/06d-location-buy-me-a-coffee.png) | UP again: the QR code |

## Skies

The **Now** screen over each kind of backdrop, in [skies/](skies): [clear day](skies/01-clear-day.png), [partly cloudy](skies/02-partly-cloudy-day.png), [overcast](skies/03-overcast.png), [fog](skies/04-fog.png), [drizzle](skies/05-drizzle.png), [rain](skies/06-rain.png), [storm](skies/07-storm.png), [snow](skies/08-snow.png), [clear night](skies/09-clear-night.png) and [rain at night](skies/10-rain-night.png).

## Regenerating

After changing the drawing code, redo the pictures from the project folder:

```
pip install pillow numpy
python3 tools/make_mockups.py --font /path/to/MonaSans-Medium.ttf
```

Get Mona Sans (SIL Open Font License) from <https://github.com/github/mona-sans>. Without `--font` a system sans-serif is used and the text widths will differ. `--out DIR` writes somewhere other than this folder. It takes a few seconds.
