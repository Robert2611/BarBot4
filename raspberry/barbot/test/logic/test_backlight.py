"""The display's backlight (B-054), on a fake /sys/class/backlight"""
# pylint: disable=missing-function-docstring
import io
import logging

import pytest

from barbot import backlight
from barbot.backlight import BacklightError, apply_brightness, find_backlight
from barbot.logic.config import BarBotConfig


@pytest.fixture(name="sysfs")
def fixture_sysfs(tmp_path, monkeypatch):
    """A backlight folder with the touchscreen's 10-0045 at full brightness"""
    monkeypatch.setenv(backlight.BACKLIGHT_DIR_ENV, str(tmp_path))
    return tmp_path


def add_backlight(sysfs, name="10-0045", maximum="255"):
    folder = sysfs / name
    folder.mkdir()
    (folder / "max_brightness").write_text(f"{maximum}\n")
    (folder / "brightness").write_text(f"{maximum}\n")
    return folder


def brightness(folder) -> str:
    return (folder / "brightness").read_text()


def test_no_backlight_folder(tmp_path, monkeypatch):
    monkeypatch.setenv(backlight.BACKLIGHT_DIR_ENV, str(tmp_path / "missing"))
    assert find_backlight() is None
    assert not apply_brightness(40)


def test_a_folder_without_a_maximum_is_skipped(sysfs):
    (sysfs / "broken").mkdir()
    add_backlight(sysfs, "nothing", maximum="none")
    add_backlight(sysfs, "off", maximum="0")
    assert find_backlight() is None
    screen = add_backlight(sysfs, "zz-screen")
    assert find_backlight().path == screen


@pytest.mark.parametrize("percent, maximum, written", [
    (40, "255", "102"),       # what looked good on the machine: about 100
    (100, "255", "255"),
    (150, "255", "255"),      # never above the maximum
    (5, "255", "26"),         # never below BRIGHTNESS_MIN
    (0, "255", "26"),
    (40, "31", "12"),         # another screen with fewer steps
    (10, "5", "1"),           # never 0, which would switch the screen off
])
def test_the_brightness_in_percent(sysfs, percent, maximum, written):
    folder = add_backlight(sysfs, maximum=maximum)
    find_backlight().set_percent(percent)
    assert brightness(folder) == written


def test_without_permission(sysfs, monkeypatch):
    add_backlight(sysfs)

    def refuse(*_):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(backlight, "_write", refuse)
    with pytest.raises(BacklightError, match="install.sh"):
        find_backlight().set_percent(40)


def test_a_brightness_that_cannot_be_written(sysfs):
    folder = add_backlight(sysfs)
    (folder / "brightness").unlink()
    (folder / "brightness").mkdir()
    with pytest.raises(BacklightError, match="kann nicht gesetzt werden"):
        find_backlight().set_percent(40)


def test_applied_at_start(sysfs):
    folder = add_backlight(sysfs)
    assert apply_brightness(40)
    assert brightness(folder) == "102"


def test_a_failure_at_start_is_only_logged(sysfs, caplog):
    folder = add_backlight(sysfs)
    (folder / "brightness").unlink()
    (folder / "brightness").mkdir()
    with caplog.at_level(logging.WARNING):
        assert not apply_brightness(40)
    assert "Brightness not set" in caplog.text


@pytest.mark.parametrize("stored, loaded", [
    ("60", 60), ("300", 100), ("0", 10), ("-5", 10), ("hell", 40), ("true", 40),
])
def test_the_config_keeps_the_screen_visible(stored, loaded):
    config = BarBotConfig(load_on_init=False)
    assert config.screen_brightness == 40
    config.load(io.StringIO(f"screen_brightness: {stored}\n"))
    assert config.screen_brightness == loaded
