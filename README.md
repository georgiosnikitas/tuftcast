# Tuftcast

[![CodeQL workflow status on main](https://github.com/georgiosnikitas/tuftcast/actions/workflows/github-code-scanning/codeql/badge.svg?branch=main)](https://github.com/georgiosnikitas/tuftcast/actions/workflows/github-code-scanning/codeql)
[![Advanced Security enabled](https://img.shields.io/badge/Advanced%20Security-enabled-brightgreen)](https://github.com/georgiosnikitas/tuftcast/security)
[![Release workflow status](https://github.com/georgiosnikitas/tuftcast/actions/workflows/release.yml/badge.svg?event=push)](https://github.com/georgiosnikitas/tuftcast/actions/workflows/release.yml)
[![Tests: unittest](https://img.shields.io/badge/Tests-unittest-blue)](tests/)
[![Hardware: Pimoroni Badgeware Tufty 2350](https://img.shields.io/badge/Hardware-Pimoroni%20Badgeware%20Tufty%202350-c51a4a)](https://shop.pimoroni.com/products/tufty-2350)
[![Programming language: Python (MicroPython)](https://img.shields.io/badge/Programming%20language-Python%20%28MicroPython%29-3776ab)](tuftcast/)
[![Location: approximate IP geolocation](https://img.shields.io/badge/Location-approximate%20IP%20geolocation-5b8c5a)](#good-to-know)
[![Weather: Open-Meteo](https://img.shields.io/badge/Weather-Open--Meteo-4a90e2)](https://open-meteo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue)](LICENSE)
[![Buy me a coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-ffdd00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/georgiosnikitas)

A weather station for the Pimoroni **Badgeware Tufty 2350**. It finds roughly where you are from your IP address and shows the forecast from [Open-Meteo](https://open-meteo.com/) across six navigation pages, with 29 selectable screen views for a 7-day forecast, plus loading and no-data screens. The backdrop animates with the weather (sun, clouds, rain, snow, storms, fog, day and night).

No API keys, no accounts.

![Overview of the six navigation pages](mockups/overview.png)

Every screen and view is in [mockups/](mockups). These are renders of the real code with sample data, not photos of the badge.
## Buttons

| Button | Does |
|---|---|
| **DOWN** | Next screen (wraps around). **Hold** it for the previous screen |
| **UP** | More on this screen: steps through its extra views (see below), then back to the main one. Where there are several, small dots at the top right of the card show which one you're on. Changing screen resets it |
| **A** | Switch units: °C, km/h, mm  ⇄  °F, mph, in (remembered). On the weather-lights view, toggle the lights instead |
| **B** | Refresh now (looks up your location again if you're on *Auto*) |
| **C** | Next place: *Auto (IP)* → the places in `config.py` → back to Auto |
| **HOME** | Back to the badge menu |

The bottom bar always shows what A, B and C will do right now, and briefly confirms the result ("Weather updated", "Update failed"). The dots on the right edge show where you are: *Now* is at the top and DOWN moves the marker down, while the screens slide up to match. The little ▲ above them lights up once you've dived into a screen with UP.

The top bar shows Wi-Fi signal strength just left of the battery icon and its remaining percentage. Dim Wi-Fi bars mean no signal reading is available. The case LEDs show an ambient pattern for the current weather. They pulse together while fetching, then fade back to the weather pattern.

To turn weather lights on or off, go to **Location**, press **UP** once for **Weather lights**, then press **A**. The choice is remembered. The fetching pulse still works when weather lights are off.

| Weather | Ambient lights |
|---|---|
| Clear | Steady glow |
| Partly cloudy | Slow breathing glow |
| Cloudy | Dim steady glow |
| Fog | Extra-slow breathing glow |
| Drizzle | Gentle sweep |
| Rain | Faster sweep |
| Snow | Staggered twinkles |
| Storm | Soft double pulse, then a pause |

## Screens

| # | Screen | Main view | UP shows |
|---|---|---|---|
| 1 | **Now** | Big temperature and animated icon, feels-like, today's high/low, wind, humidity, rain chance | **Outlook**: the next 24 hours in a sentence ("Rain from 15:00") plus what to do about it ("Take an umbrella") |
| 2 | **Hourly** | The next 24 hours: icons and temperatures every 4 hours, a temperature curve and rain-chance bars | **Rain chance**: the same strip and curve for rain probability, with the peak |
| 3 | **Week** | 7-day forecast with highs, lows and rain chance | **A card per day**: high, low, rain chance, rain amount, UV and wind for Today, Tomorrow, Wednesday… |
| 4 | **Details** | Tiles for wind (with direction and gusts), humidity, UV index, pressure, cloud cover and rain today | **A chart per measurement**: wind, humidity, UV, pressure, clouds, rain chance over the next 24 hours, with the trend and peak |
| 5 | **Sun & Moon** | Sunrise, sunset, daylight length, moon phase and how much of it is lit | **Day by day**: the same for the next 6 days |
| 6 | **Location** | The place, coordinates, how the location was found, timezone, last update, battery and Wi-Fi network | **Weather lights**: on/off; **Buttons**: a cheat sheet; **Buy me a coffee**: a QR code and link |

## Requirements

Badgeware firmware **v3.0.0 or newer** (built and checked against v3.1.1). The badge may ship with the older v1 firmware, which has a different programming interface, so tuftcast won't run on it: you'd see *"Needs Badgeware firmware v3.0 or newer"*, or `NameError: name 'badge' isn't defined` from an older copy of the app.

To update, grab `tufty-v3.1.1-micropython-with-filesystem.uf2` from the [firmware releases](https://github.com/pimoroni/tufty2350/releases/latest), then:

1. Copy off anything of your own on the badge: **updating erases its storage**.
2. Hold **BOOT** on the back, tap **RESET**, release **BOOT**. A drive called **RP2350** appears.
3. Drag the `.uf2` file onto it. The badge flashes itself and restarts.
4. Continue with *Install* below.

## Install

1. Connect the badge to your computer, then **double-tap RESET** so it shows up as a drive.
2. Put your Wi-Fi details in `secrets.py` on the drive (if they aren't there already):

   ```python
   WIFI_SSID = "your network"
   WIFI_PASSWORD = "your password"
   ```

3. Download `tuftcast.zip` from [GitHub Releases](https://github.com/georgiosnikitas/tuftcast/releases) and extract it. Copy the extracted `tuftcast/` folder into the drive's `apps/` folder. If you're installing from a checkout, copy its `tuftcast/` folder instead.
4. Eject, press RESET, and pick **tuftcast** from the menu.

### Publishing a release

After merging the changes you want to ship, tag that commit with a version in `vMAJOR.MINOR.PATCH` format and push the tag:

```sh
git tag v1.0.0
git push origin v1.0.0
```

GitHub Actions publishes the release with generated release notes and attaches `tuftcast.zip` from the tagged commit. No manual release creation is needed.

## Settings

Edit `tuftcast/config.py` on the badge:

| Setting | Default | |
|---|---|---|
| `UNITS` | `"metric"` | Starting units (`"metric"` or `"imperial"`). Button A overrides and remembers. |
| `CLOCK_24H` | `True` | 24-hour clock, or `False` for 12-hour am/pm |
| `REFRESH_MINUTES` | `30` | Automatic refresh interval, `0` = only when you press B |
| `PLACES` | London, New York, Tokyo, Sydney | Places button C cycles through. Anything the Open-Meteo geocoder understands; add a country to disambiguate (`"Paris, France"`). |

## How it behaves

- The last forecast is saved, so the app opens instantly with a "Saved copy" while it refreshes in the background.
- If an update fails, the error screen offers **B: view offline** when a forecast is available. The saved forecast is shown with its clock hidden; press B again to retry.
- Without a forecast, the error screen offers **B: try again**. The app also retries automatically after two minutes, without interrupting an offline view.
- Wi-Fi connection failures and missing credentials are handled by the app instead of the firmware error screen; a connection attempt times out after 15 seconds.
- Pressing C several times quickly only fetches the place you stop on.
- A forecast saved by an older version has no wind, humidity, pressure, cloud or UV trends, so those charts fill in after the first refresh.

## Good to know

- **IP location is approximate.** It usually gets the right city, sometimes just the right region, and a VPN will move you. Use `PLACES` and button C if it's off.
- Location is looked up with ipwho.is, falling back to geojs.io and ip-api.com. Places come from Open-Meteo's geocoder.
- Installed and confirmed working on a physical Pimoroni **Badgeware Tufty 2350**. It uses the real Open-Meteo and geolocation APIs; the desktop mock of the Badgeware drawing API supports development and screen tests.

## Troubleshooting

| Symptom | Try |
|---|---|
| "Needs Badgeware firmware v3.0 or newer", or `NameError: name 'badge' isn't defined` | The badge's firmware is too old: see *Requirements*. (Also what you get running the app on a computer instead of the badge.) |
| "Can't get the weather" | Check the message: Wi-Fi may be unavailable or `WIFI_SSID` / `WIFI_PASSWORD` in `secrets.py` may need updating (2.4 GHz networks only). The internet or a weather service may also be unavailable. Press B to retry |
| Wrong city | Add the right place to `PLACES` and press C |
| Wrong units after a reset | Button A toggles and remembers them; `UNITS` is only the starting value |

## Files

```
tuftcast/         the app: copy only this folder to the badge
├── __init__.py   app: state, buttons, background fetching, transitions
├── config.py     your settings
├── tc_net.py     Wi-Fi, IP location, geocoding, forecast requests
├── tc_data.py    weather model, units, formatting, moon phase, outlook text
├── tc_lights.py  ambient case-light patterns for each weather condition
├── tc_art.py     colours, icons, animated weather backdrop
├── tc_pages.py   six page renderers, extra views, and the header / footer
├── tc_coffee.py  the Buy Me a Coffee link and its QR code (generated, see below)
├── bmc-logo.png  the Buy Me a Coffee logo
└── icon.png      menu icon
tests/            unit tests (run on your computer, not copied to the badge)
mockups/          pictures of every screen (see mockups/README.md)
tools/            make_coffee_qr.py regenerates tc_coffee.py; make_mockups.py regenerates mockups/
LICENSE           MIT
```

## Buy me a coffee

If tuftcast is useful to you: on the **Location** screen press **UP** twice and scan the QR code with your phone, or type the link shown. It works offline, because the code is stored in the app and nothing is sent from the badge.

Forking it? Point it at your own page. The link can be at most 42 characters:

```
pip install qrcode
python3 tools/make_coffee_qr.py https://buymeacoffee.com/yourname
```

The cup is the official Buy Me a Coffee logo. It belongs to Buy Me a Coffee and is not covered by this project's MIT license.

## Tests

The tests run on a normal computer with plain Python 3 and nothing to install. The badge's drawing API, Wi-Fi and buttons are replaced by small fakes in `tests/support.py`, and the Open-Meteo replies are hand-built in `tests/fixtures.py`, so no network or badge is needed:

```
python3 -m unittest discover -s tests
```

They cover the weather model and formatters, the outlook sentences, the networking helpers (percent-encoding, name cleaning, the IP-location fallbacks, the forecast request), the button logic (DOWN tap and hold, UP views, A/B/C), the fetch, failure and retry flow, the stored QR code (its structure, and that it decodes to the link shown on screen), and a render of every screen and view in several kinds of weather so a drawing crash shows up before it reaches the badge.

The fakes can't tell you how it looks or how fast it runs on the real screen.

## License

[MIT](LICENSE)
