"""The brightness slider on the admin screen Licht & Bildschirm (B-057, B-059), on a fake backlight"""
# pylint: disable=missing-function-docstring
from pathlib import Path

import pytest
import yaml

from barbot import backlight
from barbot.gui.controls import brightness
from barbot.gui.controls.brightness import BrightnessControl
from barbot.gui.view.admin import Lighting

from .machine import Machine, use_temporary_data
from .test_firmware_update import labels
from .test_look import open_admin_overview


@pytest.fixture(name="screen")
def fixture_screen(tmp_path, monkeypatch):
    """The touchscreen's backlight, at full brightness"""
    sysfs = tmp_path / "backlight"
    folder = sysfs / "10-0045"
    folder.mkdir(parents=True)
    (folder / "max_brightness").write_text("255\n")
    (folder / "brightness").write_text("255\n")
    monkeypatch.setenv(backlight.BACKLIGHT_DIR_ENV, str(sysfs))
    return folder


@pytest.fixture(name="machine")
def fixture_machine(qtbot, monkeypatch, tmp_path):
    use_temporary_data(monkeypatch, tmp_path)
    machine = Machine(qtbot)
    machine.start()
    yield machine
    machine.stop()


def open_system(machine) -> BrightnessControl:
    open_admin_overview(machine)
    machine.tap("Licht && Bildschirm")
    assert isinstance(machine.view, Lighting)
    return machine.view.findChild(BrightnessControl)


def saved_brightness(machine):
    """The brightness in config.yaml, None before it is written"""
    path = Path(machine.bot.config._filename)  # pylint: disable=protected-access
    if not path.exists():
        return None
    return yaml.safe_load(path.read_text(encoding="utf-8")).get("screen_brightness")


def test_the_slider_sets_the_backlight_and_is_saved(machine, screen):
    control = open_system(machine)
    assert "Helligkeit: 40 %" in labels(machine)
    control.slider.setValue(60)
    assert (screen / "brightness").read_text() == "153"
    assert "Helligkeit: 60 %" in labels(machine)
    assert machine.bot.config.screen_brightness == 60
    assert saved_brightness(machine) is None  # not on every step of the slider
    machine.wait_until(lambda: saved_brightness(machine) == 60)


def test_leaving_the_screen_right_away_still_saves(machine, screen, monkeypatch):
    monkeypatch.setattr(brightness, "SAVE_DELAY_MS", 60_000)  # the timer can't be what saves
    control = open_system(machine)
    control.slider.setValue(70)
    assert saved_brightness(machine) is None
    gone = []
    control.destroyed.connect(lambda: gone.append(True))
    machine.tap("‹ Admin")
    machine.wait_until(lambda: gone)
    assert saved_brightness(machine) == 70
    assert (screen / "brightness").read_text() == "178"


def test_the_slider_keeps_the_screen_visible(machine, screen):
    control = open_system(machine)
    assert control.slider.minimum() == backlight.BRIGHTNESS_MIN
    control.slider.setValue(0)
    assert (screen / "brightness").read_text() == "26"


def test_a_screen_without_a_backlight(machine):
    control = open_system(machine)
    assert brightness.NO_BACKLIGHT in labels(machine)
    assert not control.slider.isVisibleTo(machine.view)


def test_without_permission_the_slider_says_what_to_do(machine, screen, monkeypatch):
    def refuse(*_):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(backlight, "_write", refuse)
    control = open_system(machine)
    control.slider.setValue(70)
    assert backlight.NO_PERMISSION in labels(machine)
    assert machine.bot.config.screen_brightness == 40
    assert (screen / "brightness").read_text() == "255\n"
    monkeypatch.undo()
    control.slider.setValue(75)
    assert backlight.NO_PERMISSION not in labels(machine)
