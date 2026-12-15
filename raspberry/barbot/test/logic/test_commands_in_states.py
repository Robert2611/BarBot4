"""Every command and every error code of the protocol spec, through the states (B-032).

The real states and Mainboard on the fake mainboard, which refuses what the
firmware would refuse (parameter counts and ranges from the spec). For every
command: the state that sends it sends only lines the firmware accepts, and
a refusal (NAK) doesn't stop or hang it. For every error the firmware can
report: the state of the command that reports it handles it.
"""
import pytest

from barbot.firmware import BundledFirmware
from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import COMMANDS, Command, ErrorType, is_mainboard_error
from barbot.logic.communication.connection.mockup import InstantClock, MainboardConnectionMockup
from barbot.logic.communication.mainboard import MAX_RETRIES
from barbot.logic.config import BarBotConfig, PortConfiguration, get_ingredient_by_identifier
from barbot.logic.core import BarBotContext, states
from barbot.logic.core.common import UserInputType, UserMessageType
from barbot.logic.core.idle_task import IdleTask, IdleTaskType
from barbot.logic.core.states import (
    CleaningCycleState, FirmwareUpdateState, IdleState, MixingState, StartupState, StrawState,
)
from barbot.logic.recipes.recipe import RecipeItem

GIN = get_ingredient_by_identifier("gin")
STIR = get_ingredient_by_identifier("ruehren")
SUGAR = get_ingredient_by_identifier("zucker")
V4_7_0 = 40700


class FakeTime:
    """Stands in for the time module in states.py: sleeping only advances the clock"""

    def __init__(self):
        self.now = 0.0

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class Machine:
    """The states on the fake mainboard, with a user who answers every message"""

    def __init__(self, tmp_path):
        self.fake = MainboardConnectionMockup(clock=InstantClock())
        self.fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, V4_7_0)
        self.fake.set_result_for_getter(Command.HAS_GLAS, 1)
        self.board = Mainboard(self.fake)
        self.config = BarBotConfig(load_on_init=False)
        self.config.sugar_dispenser_connected = True
        self.config.stirrer_connected = False
        self.ports = PortConfiguration(load_on_init=False)
        self.ports.update({0: GIN})
        self.context = BarBotContext()
        self.messages = []
        self.answer = UserInputType.YES
        self.reads = 0
        self.tmp_path = tmp_path
        self.context.on_message_changed = self._shown
        read_message = self.board.read_message

        def read_message_after_user():
            self._act()
            return read_message()
        self.board.read_message = read_message_after_user

    def _shown(self, message):
        if message not in (None, UserMessageType.NONE):
            self.messages.append(message)

    def _act(self):
        self.reads += 1
        if self.reads > 10000:
            raise RuntimeError(f"the state hangs, messages: {self.messages}")
        if self.context.message not in (None, UserMessageType.NONE) \
                and self.context.user_input == UserInputType.UNDEFINED:
            self.context.user_input = self.answer

    def state(self, state_class):
        return state_class(self.config, self.ports, self.board, self.context)

    def sent(self, command):
        return [line for line in self.fake.sent_lines if line.split()[0] == command]

    def connect(self):
        self.board.connect(self.fake.find_bar_bot())


@pytest.fixture(name="machine")
def fixture_machine(tmp_path, monkeypatch):
    monkeypatch.setattr(states, "time", FakeTime())
    return Machine(tmp_path)


# --- how the Pi sends each command ----------------------------------------------

def _start_up(m):
    m.connect()
    m.state(StartupState).update()


def _start_up_development_build(m):
    """a development build (v99.99.99) is also asked for its commit (B-042)"""
    m.fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, 999999)
    _start_up(m)


def _idle(m):
    m.connect()
    m.state(IdleState).update()


def _mix(m):
    """a whole drink on firmware that shows the colour modes (B-056)"""
    from barbot.logic.core.common import MixingOptions
    from barbot.logic.recipes.recipe import Recipe
    m.connect()
    recipe = Recipe()
    recipe.name = "Test"
    recipe.items = [RecipeItem(GIN, 2)]
    m.context.current_mixing_options = MixingOptions(recipe, add_straw=False, add_ice=False)
    m.state(MixingState).update()


def _get_weight(m):
    m.context.idle_tasks.append(IdleTask(IdleTaskType.GET, lambda result: None, Command.GET_WEIGHT))
    m.state(IdleState).update()


def _clean(m):
    m.context.pumps_to_clean = [0]
    m.state(CleaningCycleState).update()


def _update_firmware(m):
    image = m.tmp_path / "mainboard_ota.bin"
    image.write_bytes(b"\xe9 new firmware")
    m.context.firmware_to_install = BundledFirmware(image)
    m.state(FirmwareUpdateState).update()


SENT_BY = {
    Command.DRAFT: lambda m: m.state(MixingState)._draft_one(RecipeItem(GIN, 2)),
    Command.SET_PUMP_POWER: lambda m: m.state(MixingState)._draft_one(RecipeItem(GIN, 2)),
    Command.SUGAR: lambda m: m.state(MixingState)._draft_one(RecipeItem(SUGAR, 1)),
    Command.MIX: lambda m: m.state(MixingState)._draft_one(RecipeItem(STIR, 1)),
    Command.CRUSH: lambda m: m.state(MixingState)._add_ice_once(100),
    Command.STRAW: lambda m: m.state(StrawState).update(),
    Command.HAS_GLAS: lambda m: m.state(MixingState)._wait_for_glass(),
    Command.CLEAN: _clean,
    Command.MOVE: lambda m: m.state(IdleState).on_enter(),
    Command.HOME: lambda m: m.state(IdleState).on_enter(),
    Command.SET_LED: lambda m: m.state(IdleState).on_enter(),
    Command.PLATFORM_LED: lambda m: m.state(IdleState).on_enter(),
    Command.SET_LED_COLOR: _mix,
    Command.SET_LED_PROGRESS: _mix,
    Command.IS_IDLE: _idle,
    Command.GET_WEIGHT: _get_weight,
    Command.GET_FIRMWARE_VERSION: _start_up,
    Command.GET_FIRMWARE_COMMIT: _start_up_development_build,
    Command.GET_CONNECTED_BOARDS: _start_up,
    Command.SET_SPEED: _start_up,
    Command.SET_ACCEL: _start_up,
    Command.SET_BALANCE_CALIBRATION: _start_up,
    Command.SET_BALANCE_OFFSET: _start_up,
    Command.UPDATE_FIRMWARE: _update_firmware,
}
# commands the app never sends, and why
NOT_SENT = {
    Command.DELAY: "only for testing the firmware: the transcripts and the hardware replay",
}


def test_every_command_has_a_row():
    assert set(SENT_BY) | set(NOT_SENT) == set(COMMANDS)
    assert not set(SENT_BY) & set(NOT_SENT)


@pytest.mark.parametrize("command", sorted(SENT_BY))
def test_the_state_sends_what_the_firmware_accepts(machine, command):
    SENT_BY[command](machine)
    assert machine.sent(command), f"{command} was not sent"
    assert machine.fake.refused_lines == []


@pytest.mark.parametrize("command", sorted(SENT_BY))
def test_a_refused_command_does_not_stop_the_state(machine, command):
    # UpdateFirmware is sent once: a repeated line would end up in the image
    tries = 1 if command == Command.UPDATE_FIRMWARE else MAX_RETRIES
    for _ in range(tries):
        machine.fake.script(command, f"NAK {command}")
    SENT_BY[command](machine)
    assert len(machine.sent(command)) >= tries


# --- every error the firmware can report, from the command that reports it ---------

def _error_on(command, error, parameter=0):
    return ["ACK " + command, f"STATUS {command}", f"ERROR {command} {error.value} {parameter}"]


# error -> (the command whose state handles it, what the user is shown)
RAISED_BY = {
    ErrorType.INGREDIENT_EMPTY: (Command.DRAFT, [UserMessageType.INGREDIENT_EMPTY]),
    ErrorType.BALANCE_COMMUNICATION: (Command.DRAFT, [UserMessageType.UNKNOWN_ERROR]),
    ErrorType.I2C: (Command.CRUSH, [UserMessageType.I2C_ERROR]),
    ErrorType.STRAWS_EMPTY: (Command.STRAW, [UserMessageType.STRAWS_EMPTY]),
    ErrorType.GLAS_REMOVED: (Command.DRAFT, [UserMessageType.GLAS_REMOVED_WHILE_DRAFTING]),
    # the Pi ignores the result of Mix (B-030): a drink isn't thrown away
    ErrorType.MIXING_FAILED: (Command.MIX, []),
    ErrorType.CRUSHER_COVER_OPEN: (Command.CRUSH, [UserMessageType.CRUSHER_COVER_OPEN]),
    ErrorType.CRUSHER_TIMEOUT: (Command.CRUSH, [UserMessageType.CRUSHER_TIMEOUT]),
    ErrorType.COMMAND_ABORTED: (Command.DRAFT, [UserMessageType.UNKNOWN_ERROR]),
    ErrorType.SUGAR_DISPENSER_TIMEOUT: (Command.SUGAR, [UserMessageType.UNKNOWN_ERROR]),
    ErrorType.FIRMWARE_UPDATE_TIMEOUT: (Command.UPDATE_FIRMWARE, [UserMessageType.FIRMWARE_UPDATE_FAILED]),
    ErrorType.FIRMWARE_UPDATE_FAILED: (Command.UPDATE_FIRMWARE, [UserMessageType.FIRMWARE_UPDATE_FAILED]),
}


def test_every_mainboard_error_has_a_row():
    assert set(RAISED_BY) == {error for error in ErrorType if is_mainboard_error(error)}


@pytest.mark.parametrize("error", sorted(RAISED_BY, key=lambda error: error.value), ids=lambda error: error.name)
def test_the_state_handles_the_error(machine, error):
    command, messages = RAISED_BY[error]
    machine.answer = UserInputType.NO
    machine.fake.script(command, *_error_on(command, error))
    SENT_BY[command](machine)
    assert machine.messages == messages
    assert machine.fake.refused_lines == []
