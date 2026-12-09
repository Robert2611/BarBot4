"""Cleaning and stirring times must be ones the mainboard accepts (B-036).

Clean takes its duration in ms within a range, Mix takes whole seconds and at
least one: before, a stirring time below 1000 ms was sent as 'Mix 0' and the
mainboard refused it, so the drink wasn't stirred.
"""
import logging
from io import StringIO
from unittest.mock import MagicMock

import pytest

from barbot.logic.communication import Command
from barbot.logic.communication.protocol_spec import COMMANDS
from barbot.logic.config import barbot_config
from barbot.logic.config.barbot_config import (
    BarBotConfig, CLEANING_TIME_MAX, CLEANING_TIME_MIN, STIRRING_TIME_MIN, stirring_seconds,
)
from barbot.logic.config.ingredients import Stir
from barbot.logic.core.states import CleaningCycleState, MixingState
from barbot.logic.core.common import UserInputType
from barbot.logic.recipes.recipe import RecipeItem


def load(yaml_text: str) -> BarBotConfig:
    config = BarBotConfig(load_on_init=False)
    config.load(StringIO(yaml_text))
    return config


def test_limits_come_from_the_spec():
    clean_duration = COMMANDS[Command.CLEAN].parameters[1]
    (mix_duration,) = COMMANDS[Command.MIX].parameters
    assert (CLEANING_TIME_MIN, CLEANING_TIME_MAX) == (clean_duration.minimum, clean_duration.maximum)
    assert (clean_duration.unit, mix_duration.unit) == ("ms", "s")
    assert STIRRING_TIME_MIN == mix_duration.minimum * 1000
    assert mix_duration.maximum is None


@pytest.mark.parametrize("field", ["cleaning_time", "stirring_time"])
def test_defaults_are_accepted_by_the_firmware(field):
    default = getattr(BarBotConfig, field)
    assert getattr(load(f"{field}: {default}\n"), field) == default


@pytest.mark.parametrize("stored, expected", [
    (CLEANING_TIME_MIN, CLEANING_TIME_MIN), (4000, 4000), (CLEANING_TIME_MAX, CLEANING_TIME_MAX),
    (1, CLEANING_TIME_MIN), (CLEANING_TIME_MIN - 1, CLEANING_TIME_MIN),
    (20000, CLEANING_TIME_MAX), (CLEANING_TIME_MAX + 1, CLEANING_TIME_MAX),
])
def test_cleaning_time_is_limited(stored, expected, caplog):
    with caplog.at_level(logging.WARNING):
        config = load(f"cleaning_time: {stored}\n")
    assert config.cleaning_time == expected
    assert ("cleaning_time" in caplog.text) == (stored != expected)


@pytest.mark.parametrize("stored, expected", [
    (STIRRING_TIME_MIN, STIRRING_TIME_MIN), (2500, 2500), (60000, 60000),
    (1, STIRRING_TIME_MIN), (999, STIRRING_TIME_MIN), (0, STIRRING_TIME_MIN),
])
def test_stirring_time_has_a_minimum_but_no_maximum(stored, expected, caplog):
    with caplog.at_level(logging.WARNING):
        config = load(f"stirring_time: {stored}\n")
    assert config.stirring_time == expected
    assert ("stirring_time" in caplog.text) == (stored != expected)


@pytest.mark.parametrize("field", ["cleaning_time", "stirring_time"])
@pytest.mark.parametrize("stored", ["lang", "true", "null"])
def test_invalid_values_use_the_default(field, stored, caplog):
    with caplog.at_level(logging.WARNING):
        config = load(f"{field}: {stored}\n")
    assert getattr(config, field) == getattr(BarBotConfig, field)
    assert field in caplog.text


@pytest.mark.parametrize("milliseconds, seconds", [
    (1000, 1), (1499, 1), (1500, 2), (2500, 3), (3000, 3), (10000, 10),
    # values the config never holds after load(), still never 'Mix 0'
    (0, 1), (1, 1), (499, 1), (999, 1),
])
def test_stirring_is_sent_in_whole_seconds_of_at_least_one(milliseconds, seconds):
    assert stirring_seconds(milliseconds) == seconds
    assert isinstance(stirring_seconds(milliseconds), int)


def _state(state_class, config):
    mainboard = MagicMock()
    context = MagicMock()
    return state_class(config, MagicMock(), mainboard, context), mainboard, context


@pytest.mark.parametrize("stirring_time, seconds", [(1000, 1), (2600, 3), (3000, 3)])
def test_mixing_sends_the_stirring_seconds(stirring_time, seconds):
    config = BarBotConfig(load_on_init=False)
    config.stirring_time = stirring_time
    state, mainboard, context = _state(MixingState, config)
    context.should_abort_mixing = False
    assert state._draft_one(RecipeItem(Stir, 0))  # pylint: disable=protected-access
    mainboard.do.assert_called_once_with(Command.MIX, seconds)


def test_cleaning_sends_the_cleaning_time():
    config = load(f"cleaning_time: {CLEANING_TIME_MAX + 5000}\n")
    state, mainboard, context = _state(CleaningCycleState, config)
    context.pumps_to_clean = [3]
    context.should_abort_mixing = False
    context.user_input = UserInputType.YES
    state._wait_for_user_input = lambda: True  # pylint: disable=protected-access
    state.update()
    mainboard.do.assert_called_once_with(Command.CLEAN, 3, CLEANING_TIME_MAX)


def test_module_exports_the_limits():
    assert {"CLEANING_TIME_MIN", "CLEANING_TIME_MAX", "STIRRING_TIME_MIN",
            "stirring_seconds"} <= set(barbot_config.__all__)
