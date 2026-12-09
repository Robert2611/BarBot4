"""config.yaml and ports.yaml: round trips and broken files (B-019)."""
import io
import logging

import pytest
from hypothesis import given, strategies as st

from barbot.logic.config import barbot_config, port_config
from barbot.logic.config.barbot_config import (
    BarBotConfig, CLEANING_TIME_MAX, CLEANING_TIME_MIN, PUMP_POWER_MAX, PUMP_POWER_MIN,
    STIRRING_TIME_MIN,
)
from barbot.logic.config.ingredients import get_all_ingredients
from barbot.logic.config.port_config import PortConfiguration, PORT_COUNT

# text a user can type or a file can hold (no surrogates, which can't be UTF-8)
TEXT = st.text(st.characters(blacklist_categories=("Cs",)), max_size=30)
NUMBER = st.integers(-100000, 100000)

CONFIG_VALUES = st.fixed_dictionaries({
    "mac_address": TEXT,
    "max_speed": NUMBER,
    "max_accel": NUMBER,
    "max_cocktail_size": NUMBER,
    "admin_password": TEXT,
    "pump_power": st.integers(PUMP_POWER_MIN, PUMP_POWER_MAX),
    "pump_power_sirup": st.integers(PUMP_POWER_MIN, PUMP_POWER_MAX),
    "balance_offset": st.floats(-1e6, 1e6, allow_nan=False) | NUMBER,
    "balance_calibration": NUMBER,
    "cleaning_time": st.integers(CLEANING_TIME_MIN, CLEANING_TIME_MAX),
    "stirrer_connected": st.booleans(),
    "stirring_time": st.integers(STIRRING_TIME_MIN, 100000),
    "ice_crusher_connected": st.booleans(),
    "ice_amount": NUMBER,
    "straw_dispenser_connected": st.booleans(),
    "sugar_dispenser_connected": st.booleans(),
    "sugar_per_unit": NUMBER,
})


@given(CONFIG_VALUES)
def test_config_round_trip(values):
    config = BarBotConfig(load_on_init=False)
    for field, value in values.items():
        setattr(config, field, value)
    stream = io.StringIO()
    assert config.save(stream)
    loaded = BarBotConfig(load_on_init=False)
    assert loaded.load(io.StringIO(stream.getvalue()))
    for field, value in values.items():
        assert getattr(loaded, field) == value, field


INGREDIENT_OR_NONE = st.sampled_from([None, *get_all_ingredients()])


@given(st.fixed_dictionaries({port: INGREDIENT_OR_NONE for port in range(PORT_COUNT)}))
def test_ports_round_trip(ports):
    config = PortConfiguration(load_on_init=False)
    config.update(ports)
    stream = io.StringIO()
    assert config.save(stream)
    loaded = PortConfiguration(load_on_init=False)
    assert loaded.load(io.StringIO(stream.getvalue()))
    for port, ingredient in ports.items():
        assert loaded.ingredient_at_port(port) == ingredient


BROKEN_CONFIGS = {
    "broken_yaml": "max_speed: [\n",
    "top_level_list": "- max_speed: 10\n",
    "top_level_scalar": "just text\n",
    "tab_indent": "max_speed: 10\n\tmax_accel: 5\n",
    "speed_not_a_number": "max_speed: schnell\n",
    "speed_is_bool": "max_speed: true\n",
    "connected_not_bool": "stirrer_connected: 7\n",
    "mac_not_text": "mac_address: 12\n",
    "password_list": "admin_password: [1, 2]\n",
    "speed_is_null": "max_speed:\n",
}


@pytest.mark.parametrize("case", sorted(BROKEN_CONFIGS))
def test_broken_config_uses_defaults_and_warns(case, caplog):
    config = BarBotConfig(load_on_init=False)
    with caplog.at_level(logging.WARNING):
        config.load(io.StringIO(BROKEN_CONFIGS[case]))
    assert caplog.records, "a warning is logged"
    defaults = BarBotConfig(load_on_init=False)
    for field in config._fields:
        value = getattr(config, field)
        default = getattr(defaults, field)
        # every field keeps a value of its default's kind
        assert type(value) is type(default) or (
            isinstance(default, (int, float)) and not isinstance(value, bool)
            and isinstance(value, (int, float))), (field, value)


def test_broken_config_keeps_the_good_fields(caplog):
    config = BarBotConfig(load_on_init=False)
    config.load(io.StringIO("max_speed: schnell\nmax_accel: 123\nmac_address: '00:11:22:33:44:55'\n"))
    assert config.max_speed == BarBotConfig.max_speed
    assert config.max_accel == 123
    assert config.mac_address == "00:11:22:33:44:55"


def test_unknown_config_keys_are_ignored():
    config = BarBotConfig(load_on_init=False)
    assert config.load(io.StringIO("max_speed: 50\nunknown_key: 1\n"))
    assert config.max_speed == 50


@pytest.mark.parametrize("text", ["", "﻿max_speed: 50\n", "# nur ein Kommentar\n"])
def test_empty_or_bom_config_loads(text):
    config = BarBotConfig(load_on_init=False)
    assert config.load(io.StringIO(text))
    if "max_speed" in text:
        assert config.max_speed == 50


def test_umlauts_in_config_survive(tmp_path, monkeypatch):
    monkeypatch.setattr(barbot_config, "data_directory", str(tmp_path))
    config = BarBotConfig(load_on_init=False)
    config.admin_password = "Größe"
    assert config.save()
    loaded = BarBotConfig()
    assert loaded.admin_password == "Größe"


@pytest.mark.parametrize("content", ["max_speed: [\n", "- 1\n", b"\xff\xfe broken"])
def test_broken_config_file_is_not_overwritten_at_start(tmp_path, monkeypatch, caplog, content):
    # the user's settings (e.g. the mac address) must survive a typo
    monkeypatch.setattr(barbot_config, "data_directory", str(tmp_path))
    path = tmp_path / "config.yaml"
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")
    before = path.read_bytes()
    with caplog.at_level(logging.WARNING):
        config = BarBotConfig()
    assert path.read_bytes() == before
    assert config.max_speed == BarBotConfig.max_speed
    assert caplog.records


def test_missing_config_file_is_created_with_defaults(tmp_path, monkeypatch):
    monkeypatch.setattr(barbot_config, "data_directory", str(tmp_path))
    BarBotConfig()
    assert (tmp_path / "config.yaml").exists()


BROKEN_PORTS = {
    "broken_yaml": "0: [\n",
    "top_level_list": "- gin\n",
    "top_level_scalar": "gin\n",
    "unknown_ingredient": "0: whisky\n1: gin\n",
    "port_out_of_range": "12: gin\n1: gin\n",
    "negative_port": "-1: gin\n1: gin\n",
    "port_not_a_number": "eins: gin\n1: gin\n",
    "ingredient_not_text": "0: 5\n1: gin\n",
}


@pytest.mark.parametrize("case", sorted(BROKEN_PORTS))
def test_broken_ports_warn_and_keep_valid_ports(case, caplog):
    ports = PortConfiguration(load_on_init=False)
    with caplog.at_level(logging.WARNING):
        ports.load(io.StringIO(BROKEN_PORTS[case]))
    assert caplog.records, "a warning is logged"
    # only ports 0..11 exist, each empty or a known ingredient
    assert set(ports._list) <= set(range(PORT_COUNT))
    for ingredient in ports._list.values():
        assert ingredient is None or ingredient in get_all_ingredients()
    if "1: gin" in BROKEN_PORTS[case]:
        assert ports.ingredient_at_port(1).identifier == "gin"


@pytest.mark.parametrize("text", ["", "﻿0: gin\n", "0:\n1: ''\n"])
def test_empty_or_bom_ports_load(text):
    ports = PortConfiguration(load_on_init=False)
    assert ports.load(io.StringIO(text))
    if "gin" in text:
        assert ports.ingredient_at_port(0).identifier == "gin"


def test_broken_ports_file_is_not_overwritten_at_start(tmp_path, monkeypatch):
    monkeypatch.setattr(port_config, "data_directory", str(tmp_path))
    path = tmp_path / "ports.yaml"
    path.write_text("0: [\n", encoding="utf-8")
    ports = PortConfiguration()
    assert path.read_text(encoding="utf-8") == "0: [\n"
    assert ports.connected_ingredients == []


@pytest.mark.parametrize("text, pump_power, cleaning_time", [
    ("pump_power: voll\ncleaning_time: 99999\n", BarBotConfig.pump_power, CLEANING_TIME_MAX),
    ("pump_power: true\ncleaning_time: 5\n", BarBotConfig.pump_power, CLEANING_TIME_MIN),
    ("pump_power: 150\ncleaning_time: 500\n", PUMP_POWER_MAX, 500),
    ("pump_power: 0\n", PUMP_POWER_MIN, BarBotConfig.cleaning_time),
])
def test_settings_sent_to_the_mainboard_are_limited_one_by_one(text, pump_power, cleaning_time):
    # one bad field doesn't stop the check of the next one
    config = BarBotConfig(load_on_init=False)
    config.load(io.StringIO(text))
    assert config.pump_power == pump_power
    assert config.cleaning_time == cleaning_time


def test_save_reports_a_file_it_cannot_write(tmp_path, monkeypatch):
    missing = str(tmp_path / "missing")
    monkeypatch.setattr(barbot_config, "data_directory", missing)
    monkeypatch.setattr(port_config, "data_directory", missing)
    assert BarBotConfig(load_on_init=False).save() is False
    assert PortConfiguration(load_on_init=False).save() is False


def test_missing_ports_file_is_not_loaded(tmp_path, monkeypatch):
    monkeypatch.setattr(port_config, "data_directory", str(tmp_path))
    assert PortConfiguration(load_on_init=False).load() is False


def test_ports_file_that_is_not_utf8_leaves_all_ports_empty(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(port_config, "data_directory", str(tmp_path))
    (tmp_path / "ports.yaml").write_bytes(b"0: gin\n1: \xff\xfe\n")
    ports = PortConfiguration(load_on_init=False)
    with caplog.at_level(logging.WARNING):
        assert ports.load() is True
    assert ports.connected_ingredients == []
    assert caplog.records


def test_ports_are_loaded_when_created(tmp_path, monkeypatch):
    monkeypatch.setattr(port_config, "data_directory", str(tmp_path))
    ports = PortConfiguration(load_on_init=False)
    ports.load(io.StringIO("0: gin\n"))
    ports.save()
    assert PortConfiguration().ingredient_at_port(0).identifier == "gin"


def _identifiers(ingredients):
    return {ingredient.identifier for ingredient in ingredients}


def test_ingredient_list_filters():
    config = BarBotConfig(load_on_init=False)
    config.stirrer_connected = True
    config.sugar_dispenser_connected = False
    ports = PortConfiguration(load_on_init=False)
    ports.load(io.StringIO("0: gin\n"))
    every = _identifiers(get_all_ingredients())
    stirr = {i.identifier for i in get_all_ingredients() if i.type.name == "STIRR"}
    sugar = {i.identifier for i in get_all_ingredients() if i.type.name == "SUGAR"}
    assert stirr and sugar
    assert _identifiers(config.get_ingredient_list(ports)) == every
    assert _identifiers(config.get_ingredient_list(ports, only_normal=True)) == every - stirr - sugar
    assert _identifiers(config.get_ingredient_list(ports, only_weighed=True)) == every - stirr
    assert _identifiers(config.get_ingredient_list(ports, only_available=True)) == {"gin"} | stirr
