from unittest.mock import MagicMock

import pytest

from barbot.gui.view.admin import Settings
from barbot.logic.config.barbot_config import BarBotConfig, PUMP_POWER_MAX, PUMP_POWER_MIN


@pytest.fixture
def settings_view(qtbot):
    barbot = MagicMock()
    barbot.config = BarBotConfig(load_on_init=False)
    view = Settings(barbot, MagicMock())
    qtbot.addWidget(view)
    return view


def entry_for(view, setting):
    return next(entry for entry in view.entries if entry["setting"] == setting)


@pytest.mark.parametrize("setting", ["pump_power", "pump_power_sirup"])
def test_pump_power_can_only_be_set_to_what_the_firmware_accepts(settings_view, setting):
    widget = entry_for(settings_view, setting)["widget"]
    assert (widget.minimum(), widget.maximum()) == (PUMP_POWER_MIN, PUMP_POWER_MAX)
    widget.setValue(255)
    assert widget.value() == PUMP_POWER_MAX


@pytest.mark.parametrize("setting", ["pump_power", "pump_power_sirup"])
def test_pump_power_label_says_percent(settings_view, setting):
    name = entry_for(settings_view, setting)["name"]
    assert "%" in name and "255" not in name


def test_saving_writes_the_pump_power(settings_view):
    entry_for(settings_view, "pump_power_sirup")["widget"].setValue(80)
    settings_view._save()
    assert settings_view.barbot_.config.pump_power_sirup == 80
