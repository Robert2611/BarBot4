"""Finding the mainboard firmware that comes with the Pi software (B-040)"""
import json

import pytest

from barbot import firmware


@pytest.fixture
def bundle_dir(tmp_path, monkeypatch):
    """FIRMWARE_FILE pointed at an empty folder, no override"""
    monkeypatch.delenv(firmware.FIRMWARE_ENV, raising=False)
    monkeypatch.setattr(firmware, "FIRMWARE_FILE", tmp_path / "mainboard_ota.bin")
    return tmp_path


def test_no_firmware_when_the_file_is_missing(bundle_dir):
    assert firmware.bundled_firmware() is None


def test_release_firmware_with_its_version(bundle_dir):
    (bundle_dir / "mainboard_ota.bin").write_bytes(b"\xe9image")
    (bundle_dir / "mainboard_ota.json").write_text(
        json.dumps({"firmware_version": "v4.8.0", "commit": "1a2b3c4"}), encoding="utf-8")
    assert firmware.bundled_firmware() == firmware.BundledFirmware(
        path=bundle_dir / "mainboard_ota.bin", firmware_version="v4.8.0", commit="1a2b3c4")


def test_firmware_without_json_is_a_development_build(bundle_dir):
    (bundle_dir / "mainboard_ota.bin").write_bytes(b"\xe9image")
    assert firmware.bundled_firmware() == firmware.BundledFirmware(path=bundle_dir / "mainboard_ota.bin")


@pytest.mark.parametrize("content", [
    "not json",
    "[1, 2]",
    json.dumps({"firmware_version": 4, "commit": ""}),
])
def test_unreadable_json_counts_as_unknown_version(bundle_dir, content):
    (bundle_dir / "mainboard_ota.bin").write_bytes(b"\xe9image")
    (bundle_dir / "mainboard_ota.json").write_text(content, encoding="utf-8")
    found = firmware.bundled_firmware()
    assert found.firmware_version is None and found.commit is None


def test_environment_variable_overrides_the_bundled_file(bundle_dir, tmp_path, monkeypatch):
    (bundle_dir / "mainboard_ota.bin").write_bytes(b"\xe9bundled")
    own = tmp_path / "own" / "firmware.bin"
    own.parent.mkdir()
    own.write_bytes(b"\xe9own")
    monkeypatch.setenv(firmware.FIRMWARE_ENV, str(own))
    assert firmware.bundled_firmware() == firmware.BundledFirmware(path=own)


def test_environment_variable_to_a_missing_file_finds_nothing(bundle_dir, monkeypatch):
    (bundle_dir / "mainboard_ota.bin").write_bytes(b"\xe9bundled")
    monkeypatch.setenv(firmware.FIRMWARE_ENV, str(bundle_dir / "missing.bin"))
    assert firmware.bundled_firmware() is None
