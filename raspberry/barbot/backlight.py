"""The display's backlight (B-054): the official touchscreen's brightness can be set in
/sys/class/backlight/<name>/brightness, from 0 to max_brightness. The files belong to root;
install.sh adds a udev rule that lets the video group write the brightness."""
import logging
import os
from pathlib import Path
from typing import Optional

BACKLIGHT_DIR_ENV = "BARBOT_BACKLIGHT_DIR"
SYSTEM_BACKLIGHT_DIR = "/sys/class/backlight"
# the brightness is set in percent; below this the screen is too dark to find the slider again
BRIGHTNESS_MIN = 10
BRIGHTNESS_MAX = 100
NO_PERMISSION = "Keine Berechtigung für die Helligkeit: bitte install.sh einmal ausführen."


class BacklightError(Exception):
    """The brightness could not be set; the message is shown to the user (German)"""


def backlight_directory() -> Path:
    """Where the backlights are listed; BARBOT_BACKLIGHT_DIR overrides it (tests)"""
    return Path(os.environ.get(BACKLIGHT_DIR_ENV, SYSTEM_BACKLIGHT_DIR))


def limit_brightness(percent: int) -> int:
    """A brightness in percent within what the screen offers"""
    return max(BRIGHTNESS_MIN, min(BRIGHTNESS_MAX, int(percent)))


def _write(path: Path, text: str):
    path.write_text(text, encoding="ascii")


class Backlight:
    """One backlight, e.g. 10-0045 for the official 7" touchscreen"""

    def __init__(self, path: Path, max_brightness: int):
        self.path = path
        self.max_brightness = max_brightness

    def set_percent(self, percent: int):
        """Set the brightness, limited to BRIGHTNESS_MIN..BRIGHTNESS_MAX percent"""
        value = max(1, round(self.max_brightness * limit_brightness(percent) / 100))
        try:
            _write(self.path / "brightness", str(value))
        except PermissionError as e:
            raise BacklightError(NO_PERMISSION) from e
        except OSError as e:
            raise BacklightError(f"Die Helligkeit kann nicht gesetzt werden: {e.strerror or e}") from e


def find_backlight() -> Optional[Backlight]:
    """The first backlight that tells its maximum, or None if the screen has none"""
    try:
        candidates = sorted(backlight_directory().iterdir())
    except OSError:
        return None
    for candidate in candidates:
        try:
            maximum = int((candidate / "max_brightness").read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            continue
        if maximum > 0:
            return Backlight(candidate, maximum)
    return None


def apply_brightness(percent: int) -> bool:
    """Set the saved brightness at start; a screen without a backlight or a missing
    permission is logged, never raised. Returns whether it was set."""
    backlight = find_backlight()
    if backlight is None:
        logging.info("No backlight found, brightness not set")
        return False
    try:
        backlight.set_percent(percent)
    except BacklightError as e:
        logging.warning("Brightness not set: %s", e)
        return False
    return True
