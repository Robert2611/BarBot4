"""The mainboard firmware that comes with this version of the Pi software (B-040)

The release workflow builds the mainboard firmware from the same commit as the
Pi software and puts it here before it builds the wheel:
- mainboard_ota.bin: the firmware image for an update over Bluetooth (B-038)
- mainboard_ota.json: {"firmware_version": "v4.8.0", "commit": "<sha>"}, what
  the firmware reports and where it was built from

Neither file is in git. In an editable install (a checkout on the Pi), copy a
firmware.bin you built with `pio run` to mainboard_ota.bin here, or point the
environment variable BARBOT_FIRMWARE at it. Without a .json next to it, the
firmware counts as a development build whose version isn't known.
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

FIRMWARE_FILE = Path(__file__).parent / "mainboard_ota.bin"

# overrides FIRMWARE_FILE, for a firmware built by hand
FIRMWARE_ENV = "BARBOT_FIRMWARE"


@dataclass(frozen=True)
class BundledFirmware:
    """A mainboard firmware image and what is known about it"""

    path: Path
    # as the firmware reports it (GetFirmwareVersion), None for an unknown build
    firmware_version: Optional[str] = None
    commit: Optional[str] = None


def bundled_firmware() -> Optional[BundledFirmware]:
    """The firmware that comes with this installation, or None if there is none"""
    override = os.environ.get(FIRMWARE_ENV)
    path = Path(override) if override else FIRMWARE_FILE
    if not path.is_file():
        return None
    try:
        with open(path.with_suffix(".json"), encoding="utf-8") as f:
            info = json.load(f)
    except (OSError, ValueError):
        info = {}
    if not isinstance(info, dict):
        info = {}
    return BundledFirmware(
        path=path,
        firmware_version=_text(info.get("firmware_version")),
        commit=_text(info.get("commit")),
    )


def _text(value) -> Optional[str]:
    return value if isinstance(value, str) and value else None
