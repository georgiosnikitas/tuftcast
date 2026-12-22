"""Shared test scaffolding: puts the app on sys.path and fakes the badge firmware.

The firmware injects globals such as `screen`, `badge` and `shape` into every
module, and ships a `wifi` module. None of that exists on a computer, so
`install_firmware()` provides stand-ins that are just good enough to import and
run the drawing and app code.
"""

import builtins
import importlib.util
import os
import sys
import types
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT, "tuftcast")
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

BUTTONS = {"A": 1, "B": 2, "C": 3, "UP": 4, "DOWN": 5, "HOME": 6}


class FakeBadge:
    """Buttons are per-frame events, like the real firmware: set them, run one frame, they clear."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.ticks = 100000
        self.down = set()
        self.up = set()
        self.battery = 80
        self.light = 0.0
        self.lights = (0.0,) * 4

    def mode(self, _mode):
        pass

    def battery_level(self):
        return self.battery

    def caselights(self, *levels):
        self.lights = levels * 4 if len(levels) == 1 else levels
        self.light = self.lights[0]

    def pressed(self, button):
        return button in self.down

    def released(self, button):
        return button in self.up


class FakeState:
    saved = {}

    @classmethod
    def load(cls, name, store):
        pass

    @classmethod
    def save(cls, name, store):
        cls.saved[name] = dict(store)


def _measure(text, size):
    return (len(text) * size * 0.55, size * 1.2)


def install_firmware():
    """Adds the firmware globals to builtins and a stub `wifi` module (safe to call repeatedly)."""
    if "wifi" not in sys.modules:
        wifi = types.ModuleType("wifi")
        wifi.connect = lambda: True
        sys.modules["wifi"] = wifi

    if "network" not in sys.modules:
        station = types.SimpleNamespace(isconnected=lambda: False)
        sys.modules["network"] = types.SimpleNamespace(STA_IF=0, WLAN=lambda _mode: station)

    if hasattr(builtins, "badge") and isinstance(builtins.badge, FakeBadge):
        builtins.badge.reset()
        builtins.screen.reset_mock()
        return builtins.badge

    screen = mock.MagicMock(name="screen")
    screen.measure_text.side_effect = _measure
    stubs = {
        "screen": screen,
        "badge": FakeBadge(),
        "color": mock.MagicMock(name="color"),
        "shape": mock.MagicMock(name="shape"),
        "brush": mock.MagicMock(name="brush"),
        "image": mock.MagicMock(name="image"),
        "font": mock.MagicMock(name="font"),
        "vec2": mock.MagicMock(name="vec2"),
        "State": FakeState,
        "run": mock.MagicMock(name="run"),
        "HIRES": 1,
        "VSYNC": 2,
    }
    for name, number in BUTTONS.items():
        stubs["BUTTON_" + name] = number
    for name, value in stubs.items():
        setattr(builtins, name, value)
    return builtins.badge


def load_app(places=None):
    """Imports a fresh copy of tuftcast/__init__.py (it builds its App at import time)."""
    badge = install_firmware()
    FakeState.saved = {}
    spec = importlib.util.spec_from_file_location("tuftcast_app", os.path.join(APP_DIR, "__init__.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules["tuftcast_app"] = module
    spec.loader.exec_module(module)
    if places is not None:
        module.PLACES = list(places)
    return module, badge


def frame(app, badge, dt=16, press=(), release=()):
    """Advances the clock and runs one app frame with the given button events."""
    badge.ticks += dt
    badge.down = {BUTTONS[b] for b in press}
    badge.up = {BUTTONS[b] for b in release}
    try:
        app.update()
    finally:
        badge.down = set()
        badge.up = set()
