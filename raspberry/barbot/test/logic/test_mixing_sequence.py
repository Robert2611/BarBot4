"""The commands of a whole drink, in order (B-023: mutation testing found
LED commands, the sirup pump power, the way home and the progress unchecked)."""
import pytest

from barbot.logic.communication.common import LEDMode, PlatformLEDMode
from barbot.logic.config import get_ingredient_by_identifier
from barbot.logic.core.common import MixingOptions, UserMessageType
from barbot.logic.recipes.recipe import Recipe, RecipeItem
from barbot.test.logic.test_state_protocol_errors import GIN, Machine, RecordingTime

SIRUP = get_ingredient_by_identifier("sirup kokos")


@pytest.fixture(name="machine")
def fixture_machine(monkeypatch):
    from barbot.logic.core import states
    monkeypatch.setattr(states, "time", RecordingTime())
    machine = Machine()
    machine.state._ports.update({0: GIN, 3: SIRUP})
    machine.state._config.pump_power = 80
    machine.state._config.pump_power_sirup = 55
    machine.progress = []
    machine.context.on_mixing_progress_changed = machine.progress.append
    machine.finished = []
    machine.context.on_mixing_finished = machine.finished.append
    return machine


def order(machine, *items, ice=False, straw=False):
    recipe = Recipe()
    recipe.name = "Test"
    recipe.items = [RecipeItem(ingredient, amount) for ingredient, amount in items]
    machine.context.current_mixing_options = MixingOptions(recipe, add_straw=straw, add_ice=ice)
    machine.fake.set_result_for_getter("HasGlas", 1)
    return recipe


def commands(machine):
    """What the Pi sent, without the polling in between"""
    return [line for line in machine.fake.sent_lines
            if line.split()[0] not in ("IsIdle", "HasGlas", "GetWeight")]


def test_a_drink_with_ice_and_straw(machine):
    recipe = order(machine, (GIN, 4), (SIRUP, 2), ice=True, straw=True)
    machine.state.update()
    assert commands(machine) == [
        f"PlatformLED {PlatformLEDMode.ROTATE.value}",
        f"PlatformLED {PlatformLEDMode.CHASE.value}",
        f"SetLED {LEDMode.DRAFT_POSITION.value}",
        "SetPumpPower 80", "Draft 0 40",
        "SetPumpPower 55", "Draft 3 20",
        "Crush 100",
        "Move 0",
        "Straw",
        f"PlatformLED {PlatformLEDMode.BLINK.value}",
        f"SetLED {LEDMode.POSITION_WATERFALL.value}",
        f"PlatformLED {PlatformLEDMode.OFF.value}",
    ]
    assert machine.progress == [0, 1, 2, 3, 4]
    assert machine.finished == [recipe]
    assert UserMessageType.MIXING_DONE_REMOVE_GLAS in machine.user.messages


def test_a_drink_without_ice_and_straw_still_goes_home(machine):
    order(machine, (GIN, 4))
    machine.state.update()
    assert "Move 0" in commands(machine)
    assert machine.progress == [0, 1]


def test_an_abort_between_ingredients_still_goes_home(machine):
    from barbot.logic.core.states import IdleState
    order(machine, (GIN, 4), (SIRUP, 2), ice=True, straw=True)

    def abort_after_the_first(progress):
        machine.progress.append(progress)
        if progress == 1:
            machine.context.should_abort_mixing = True
    machine.context.on_mixing_progress_changed = abort_after_the_first
    assert machine.state.update() is IdleState
    sent = commands(machine)
    assert [line for line in sent if line.split()[0] in ("Draft", "Crush", "Straw", "Move")] == [
        "Draft 0 40", "Move 0"]
    assert machine.finished == []


# --- pacing: the bot asks the board about every MIN_IDLE_TIME_SEC -------------

class SlowBoardTime(RecordingTime):
    """RecordingTime where every IsIdle answer takes `answer_time`"""

    def __init__(self, answer_time):
        super().__init__()
        self.now = 1000.0
        self.answer_time = answer_time


def slow_is_idle(machine, clock):
    get = machine.board.get

    def timed_get(command, *parameters):
        clock.now += clock.answer_time
        return get(command, *parameters)
    machine.board.get = timed_get


@pytest.mark.parametrize("answer_time, pause", [(0.03, 0.07), (0.1, None), (0.2, None)])
def test_idle_fills_up_to_the_minimum_idle_time(monkeypatch, answer_time, pause):
    from barbot.logic.core import states
    clock = SlowBoardTime(answer_time)
    monkeypatch.setattr(states, "time", clock)
    machine = Machine()
    machine.fake.set_result_for_getter("GetFirmwareVersion", 40700)
    assert machine.board.connect(machine.fake.find_bar_bot())
    assert machine.board.supports_is_idle_command
    slow_is_idle(machine, clock)
    idle = states.IdleState(machine.state._config, machine.state._ports, machine.board, machine.context)
    assert idle.update() is None
    assert clock.sleeps == ([] if pause is None else [pytest.approx(pause)])


def test_a_delay_keeps_asking_the_board(monkeypatch):
    from barbot.logic.core import states
    clock = SlowBoardTime(0.03)
    monkeypatch.setattr(states, "time", clock)
    machine = Machine()
    slow_is_idle(machine, clock)
    machine.state._delay_and_keep_communicating(1)
    # 0.03 s for the answer, 0.07 s pause: ten rounds in one second
    assert len(machine.sent("IsIdle")) == 10
    assert clock.sleeps == [pytest.approx(0.07)] * 10
