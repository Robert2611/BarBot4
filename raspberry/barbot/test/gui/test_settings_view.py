from unittest.mock import MagicMock

import pytest

from barbot.gui.view.admin import Cleaning, MachineSettings, Modules
from barbot.logic.config.barbot_config import (
    BarBotConfig, CLEANING_TIME_MAX, CLEANING_TIME_MIN, PUMP_POWER_MAX, PUMP_POWER_MIN,
    STIRRING_TIME_MIN,
)


"""The settings, split up on the admin pages they belong to (B-059): the tuning values on
Maschine, the cleaning time on Reinigen, the board values on Module"""
PAGE_OF = {"pump_power": MachineSettings, "pump_power_sirup": MachineSettings,
           "max_speed": MachineSettings, "cleaning_time": Cleaning, "stirring_time": Modules}


@pytest.fixture
def make_view(qtbot):
    barbot = MagicMock()
    barbot.config = BarBotConfig(load_on_init=False)
    barbot.connected_boards = []

    def make(view_class):
        view = view_class(barbot, MagicMock())
        qtbot.addWidget(view)
        return view
    return make


@pytest.fixture
def settings_view(make_view):
    """The pages the settings asked for are on, made when first asked"""
    return Pages(make_view)


class Pages:
    """The admin pages with settings, standing in for the one settings page of before"""

    def __init__(self, make_view):
        self._make_view = make_view
        self._views = {}

    def view_of(self, setting):
        page = PAGE_OF[setting]
        if page not in self._views:
            self._views[page] = self._make_view(page)
        return self._views[page]

    def _save(self):
        for view in self._views.values():
            view._save()

    @property
    def barbot_(self):
        return self.view_of("max_speed").barbot_


def entry_for(pages, setting):
    view = pages.view_of(setting)
    return next(entry for entry in view._entries if entry["setting"] == setting)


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


def test_cleaning_time_can_only_be_set_to_what_the_firmware_accepts(settings_view):
    """Clean refuses durations outside its range (B-036)"""
    widget = entry_for(settings_view, "cleaning_time")["widget"]
    assert (widget.minimum(), widget.maximum()) == (CLEANING_TIME_MIN, CLEANING_TIME_MAX)
    widget.setValue(20000)
    assert widget.value() == CLEANING_TIME_MAX
    widget.setValue(1)
    assert widget.value() == CLEANING_TIME_MIN


def test_stirring_time_is_at_least_one_second(settings_view):
    """Mix takes whole seconds, at least one: less was sent as 'Mix 0' (B-036)"""
    widget = entry_for(settings_view, "stirring_time")["widget"]
    assert widget.minimum() == STIRRING_TIME_MIN == 1000
    assert widget.singleStep() == 1000
    widget.setValue(1)
    assert widget.value() == STIRRING_TIME_MIN


def test_saving_writes_the_cleaning_and_stirring_time(settings_view):
    entry_for(settings_view, "cleaning_time")["widget"].setValue(4000)
    entry_for(settings_view, "stirring_time")["widget"].setValue(5000)
    settings_view._save()
    config = settings_view.barbot_.config
    assert (config.cleaning_time, config.stirring_time) == (4000, 5000)
