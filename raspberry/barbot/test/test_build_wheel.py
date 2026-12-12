# pylint: disable=missing-module-docstring, missing-function-docstring
"""Tests for raspberry/ci/build_wheel.py, the release wheel with the mainboard firmware (B-040).

Building a real wheel is left to CI (the mainboard firmware job runs the script)."""
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "ci" / "build_wheel.py"
_spec = importlib.util.spec_from_file_location("build_wheel", SCRIPT)
build_wheel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_wheel)

FIRMWARE = b"\xe9firmware image"
INFO = {"firmware_version": "v4.8.0", "commit": "1a2b3c4"}


def make_wheel(path: Path, leave_out=(), firmware=FIRMWARE, info=None, extra=()) -> Path:
    files = {
        "barbot/__init__.py": b"",
        "barbot-4.8.0.dist-info/METADATA": b"Name: barbot",
        "barbot/firmware/__init__.py": b"",
        "barbot/firmware/mainboard_ota.bin": firmware,
        "barbot/firmware/mainboard_ota.json": json.dumps(info or INFO).encode(),
        "recipe-collections/standard-set/set.yaml": b"name: Standard",
        **{name: b"" for name in extra},
    }
    wheel = path / "barbot-4.8.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as z:
        for name, content in files.items():
            if not any(name.startswith(prefix) for prefix in leave_out):
                z.writestr(name, content)
    return wheel


@pytest.fixture
def firmware(tmp_path) -> Path:
    path = tmp_path / "firmware.bin"
    path.write_bytes(FIRMWARE)
    return path


def test_a_complete_wheel_passes(tmp_path, firmware):
    build_wheel.check_wheel(make_wheel(tmp_path), firmware, "v4.8.0", "1a2b3c4")


@pytest.mark.parametrize("leave_out", [
    "barbot/firmware/mainboard_ota.bin",
    "barbot/firmware/mainboard_ota.json",
    "barbot/firmware/__init__.py",
    "recipe-collections/",
])
def test_a_wheel_without_a_file_fails(tmp_path, firmware, leave_out):
    with pytest.raises(SystemExit, match="lacks"):
        build_wheel.check_wheel(make_wheel(tmp_path, leave_out=(leave_out,)), firmware, "v4.8.0", "1a2b3c4")


@pytest.mark.parametrize("extra", ["ci/build_wheel.py", "tools/make_gui_assets.py",
                                   "build/lib/barbot/__init__.py", "conftest.py"])
def test_a_wheel_with_other_top_level_files_fails(tmp_path, firmware, extra):
    """everything at the top of the wheel lands in site-packages (B-045)"""
    with pytest.raises(SystemExit, match="installs more than"):
        build_wheel.check_wheel(make_wheel(tmp_path, extra=(extra,)), firmware, "v4.8.0", "1a2b3c4")


def test_a_wheel_with_another_firmware_fails(tmp_path, firmware):
    with pytest.raises(SystemExit, match="another firmware"):
        build_wheel.check_wheel(make_wheel(tmp_path, firmware=b"other"), firmware, "v4.8.0", "1a2b3c4")


def test_a_wheel_with_the_wrong_info_fails(tmp_path, firmware):
    with pytest.raises(SystemExit, match="wrong firmware info"):
        build_wheel.check_wheel(make_wheel(tmp_path), firmware, "v99.99.99", "1a2b3c4")


@pytest.mark.parametrize("name, version", [
    ("barbot-4.8.0-py3-none-any.whl", "4.8.0"),
    ("barbot-4.8.1.dev3-py3-none-any.whl", "4.8.1.dev3"),
])
def test_wheel_version_from_the_file_name(name, version):
    assert build_wheel.wheel_version(Path(name)) == version


def test_refuses_to_overwrite_a_firmware_in_the_checkout(tmp_path, firmware, monkeypatch):
    """a firmware someone put there by hand (editable install) must not end up in a release"""
    own = tmp_path / "mainboard_ota.bin"
    own.write_bytes(b"own build")
    monkeypatch.setattr(build_wheel, "FIRMWARE_FILE", own)
    monkeypatch.setattr(build_wheel, "INFO_FILE", tmp_path / "mainboard_ota.json")
    with pytest.raises(SystemExit, match="exists already"):
        build_wheel.build_wheel(firmware, "v4.8.0", "1a2b3c4", tmp_path / "dist")
    assert own.read_bytes() == b"own build"
