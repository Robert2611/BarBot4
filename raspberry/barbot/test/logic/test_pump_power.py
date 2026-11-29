"""Pump power settings must stay in the range the mainboard accepts (B-025).

The firmware's SetPumpPower takes a percentage 1..100 and answers NAK
otherwise, which makes the Pi skip the ingredient with an 'unknown error'.
"""
import logging
import re
from io import StringIO
from pathlib import Path

import pytest

from barbot.logic.config import barbot_config
from barbot.logic.config.barbot_config import BarBotConfig, PUMP_POWER_MAX, PUMP_POWER_MIN

COMMAND_TABLE = Path(__file__).resolve().parents[4] / "firmware" / "mainboard" / "src" / "ProtocolCommands.cpp"
PUMP_POWER_FIELDS = ["pump_power", "pump_power_sirup"]


def load(yaml_text: str) -> BarBotConfig:
    config = BarBotConfig(load_on_init=False)
    config.load(StringIO(yaml_text))
    return config


def test_limits_match_the_firmware():
    source = COMMAND_TABLE.read_text(encoding="utf-8")
    block = source[source.index('"SetPumpPower"'):]
    match = re.search(r"if \(a > (\d+) && a <= (\d+)\)", block)
    assert match, "SetPumpPower range check not found in ProtocolCommands.cpp"
    assert (PUMP_POWER_MIN, PUMP_POWER_MAX) == (int(match.group(1)) + 1, int(match.group(2)))


@pytest.mark.parametrize("field", PUMP_POWER_FIELDS)
def test_defaults_are_accepted_by_the_firmware(field):
    assert PUMP_POWER_MIN <= getattr(BarBotConfig(load_on_init=False), field) <= PUMP_POWER_MAX


@pytest.mark.parametrize("field", PUMP_POWER_FIELDS)
def test_missing_value_uses_the_default(field):
    assert getattr(load("max_speed: 200\n"), field) == getattr(BarBotConfig, field)


@pytest.mark.parametrize("field", PUMP_POWER_FIELDS)
@pytest.mark.parametrize("stored", [1, 37, 100])
def test_valid_values_are_kept(field, stored):
    assert getattr(load(f"{field}: {stored}\n"), field) == stored


@pytest.mark.parametrize("field", PUMP_POWER_FIELDS)
@pytest.mark.parametrize("stored, expected", [(255, 100), (101, 100), (0, 1), (-5, 1), (55.7, 55)])
def test_out_of_range_values_are_limited_with_a_warning(field, stored, expected, caplog):
    with caplog.at_level(logging.WARNING):
        config = load(f"{field}: {stored}\n")
    assert getattr(config, field) == expected
    assert field in caplog.text


@pytest.mark.parametrize("field", PUMP_POWER_FIELDS)
@pytest.mark.parametrize("stored", ["viel", "true", "null"])
def test_invalid_values_use_the_default_with_a_warning(field, stored, caplog):
    with caplog.at_level(logging.WARNING):
        config = load(f"{field}: {stored}\n")
    assert getattr(config, field) == getattr(BarBotConfig, field)
    assert field in caplog.text


def test_other_settings_are_not_limited():
    config = load("max_speed: 900\npump_power: 255\n")
    assert config.max_speed == 900


def test_limited_value_is_saved_back_correctly():
    config = load("pump_power_sirup: 255\n")
    out = StringIO()
    config.save(out)
    assert "pump_power_sirup: 100" in out.getvalue()


def test_module_exports_the_limits():
    assert barbot_config.PUMP_POWER_MIN == 1
    assert barbot_config.PUMP_POWER_MAX == 100
