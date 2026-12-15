"""Details of the states that mutation testing found unchecked (B-048): the
firmware update state, startup, waiting for the user, and the mixing loops.

Real Mainboard and BarBotContext on the scriptable fake mainboard, with the
simulated user of test_state_protocol_errors."""
import pytest

from barbot.firmware import BundledFirmware
from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import (
    BoardType, CommunicationResult, ErrorType, PlatformLEDMode,
)
from barbot.logic.communication.connection.mockup import DISCONNECT
from barbot.logic.communication.protocol_spec import FIRMWARE_UPDATE_CHUNK_SIZE
from barbot.logic.core import BarBot, states
from barbot.logic.core.common import MixingOptions, UserInputType, UserMessageType, UserNoticeType
from barbot.logic.core.states import (
    ConnectingState, FirmwareUpdateState, IdleState, MixingState, StartupState, StrawState,
)
from barbot.logic.recipes.recipe import Recipe, RecipeItem
from barbot.test.logic.test_state_protocol_errors import GIN, Machine, RecordingTime

MAC = "12:34:56:78:9A:BC"


@pytest.fixture(name="clock")
def fixture_clock(monkeypatch):
    clock = RecordingTime()
    monkeypatch.setattr(states, "time", clock)
    return clock


@pytest.fixture(name="machine")
def fixture_machine(clock):
    return Machine()


def make_state(machine, state_class):
    old = machine.state
    return state_class(old._config, old._ports, machine.board, machine.context)


# --- firmware update state --------------------------------------------------------

@pytest.fixture(name="update")
def fixture_update(machine, tmp_path):
    """FirmwareUpdateState with an image of two and a half chunks"""
    image = tmp_path / "mainboard_ota.bin"
    image.write_bytes(bytes(FIRMWARE_UPDATE_CHUNK_SIZE * 5 // 2))
    machine.state._config.mac_address = MAC
    machine.context.firmware_to_install = BundledFirmware(image, "v4.8.0")
    machine.fake.firmware_version_after_update = 40800
    machine.progress = []
    machine.context.on_mixing_progress_changed = machine.progress.append
    connected_to = []
    connect = machine.board.connect

    def recording_connect(identifier):
        connected_to.append(identifier)
        return connect(identifier)
    machine.board.connect = recording_connect
    machine.connected_to = connected_to
    return make_state(machine, FirmwareUpdateState)


def test_the_update_reports_its_progress_in_percent(machine, update):
    assert update.update() is StartupState
    # starts at 0, then after each chunk the part of the image sent
    assert machine.progress == [0, 40, 80, 100]
    # it worked: a note, nothing to confirm
    assert machine.user.messages == []
    assert machine.user.notices == [UserNoticeType.FIRMWARE_UPDATE_DONE]


def test_the_update_is_taken_from_the_context_once(machine, update):
    machine.context.mixing_progress = 55
    machine.progress.clear()
    update.update()
    assert machine.context.firmware_to_install is None
    assert machine.progress[0] == 0


def test_the_update_connects_again_to_the_configured_board(machine, update):
    assert update.update() is StartupState
    assert machine.connected_to == [MAC]


class BoardThatDoesNotComeBack:
    """After the update the board doesn't answer; records when the Pi tried"""

    def __init__(self, machine, clock):
        self.clock = clock
        self.tries = []
        machine.board.connect = self.try_
        machine.board.read_firmware_version = self.try_

    def try_(self, *_args):
        self.tries.append(self.clock.now)
        return False


def test_the_update_gives_up_after_the_reconnect_timeout(machine, update, clock, monkeypatch):
    monkeypatch.setattr(states, "FIRMWARE_RESTART_WAIT_SEC", 2)
    monkeypatch.setattr(states, "FIRMWARE_RECONNECT_TIMEOUT_SEC", 4)
    monkeypatch.setattr(states, "FIRMWARE_RECONNECT_PAUSE_SEC", 1)
    board = BoardThatDoesNotComeBack(machine, clock)
    assert update.update() is ConnectingState
    assert machine.user.messages == [UserMessageType.FIRMWARE_UPDATE_FAILED]
    assert machine.user.notices == []
    # tries from the start of the timeout until just before its end, not at it
    start = board.tries[0]
    assert [t - start for t in board.tries] == [0, 1, 2, 3]


def test_the_update_connects_until_the_board_reports_a_version(machine, update, monkeypatch):
    """A board still homing answers no version (v0.0.0): connect again"""
    connect = machine.board.connect
    answers = []

    def connect_while_homing(identifier):
        result = connect(identifier)
        if len(answers) < 2:
            answers.append("homing")
            machine.board._firmware_version = states.FirmwareVersion(0, 0, 0)
            machine.fake._connected = False
        return result
    machine.board.connect = connect_while_homing
    assert update.update() is StartupState
    assert len(answers) == 2
    assert machine.user.notices == [UserNoticeType.FIRMWARE_UPDATE_DONE]


# --- startup --------------------------------------------------------------------

def test_no_answer_means_no_boards(machine):
    startup = make_state(machine, StartupState)
    assert startup._parse_connected_boards(None) == []
    assert startup._parse_connected_boards("0") == []
    assert startup._parse_connected_boards(str(1 << BoardType.MIXER.value)) == [BoardType.MIXER]


def test_the_connected_boards_come_from_the_board(machine):
    startup = make_state(machine, StartupState)
    boards = (1 << BoardType.BALANCE.value) | (1 << BoardType.STRAW.value)
    machine.fake.set_result_for_getter("GetConnectedBoards", boards)
    startup._update_connected_boards_list()
    assert machine.context.connected_boards == [BoardType.BALANCE, BoardType.STRAW]


def test_the_connected_boards_stay_without_an_answer(machine):
    startup = make_state(machine, StartupState)
    machine.context.connected_boards = [BoardType.BALANCE]
    for _ in range(3):
        machine.fake.script("GetConnectedBoards", "NAK GetConnectedBoards")
    startup._update_connected_boards_list()
    assert machine.context.connected_boards == [BoardType.BALANCE]


# --- waiting for the user --------------------------------------------------------

def test_waiting_for_the_user_is_false_when_aborted(machine):
    machine.context.should_abort_mixing = True
    assert machine.state._wait_for_user_input() is False
    machine.context.should_abort_mixing = False
    machine.context.message = UserMessageType.PLACE_GLAS
    assert machine.state._wait_for_user_input() is True


def test_asking_for_a_straw_is_false_when_aborted(machine):
    machine.context.should_abort_mixing = True
    assert machine.state._ask_for_straw_retry() is False


@pytest.mark.parametrize("answer, retry", [(UserInputType.YES, True), (UserInputType.NO, False)])
def test_asking_for_a_straw_follows_the_answer(machine, answer, retry):
    machine.user.answer = answer
    assert machine.state._ask_for_straw_retry() is retry
    assert machine.user.messages == [UserMessageType.STRAWS_EMPTY]


def test_waiting_for_a_glass_blinks_the_platform(machine):
    machine.fake.set_result_for_getter("HasGlas", 0)
    machine.user.answer = UserInputType.NO
    assert machine.state._wait_for_glass() is False
    assert machine.sent("PlatformLED") == [f"PlatformLED {PlatformLEDMode.BLINK.value}"]


def test_a_glass_already_there_needs_no_blinking(machine):
    machine.fake.set_result_for_getter("HasGlas", 1)
    assert machine.state._wait_for_glass() is True
    assert machine.sent("PlatformLED") == []


def test_ice_error_without_the_remaining_amount(machine):
    result = CommunicationResult(ErrorType.INGREDIENT_EMPTY, [])
    assert machine.state._get_remaining_ice_amount(result) == 0
    assert machine.user.messages == [UserMessageType.ICE_EMPTY]


# --- mixing ---------------------------------------------------------------------

def order(machine, ice=False, straw=False):
    recipe = Recipe()
    recipe.name = "Test"
    recipe.items = [RecipeItem(GIN, 2)]
    machine.context.current_mixing_options = MixingOptions(recipe, add_straw=straw, add_ice=ice)
    machine.fake.set_result_for_getter("HasGlas", 1)
    machine.finished = []
    machine.context.on_mixing_finished = machine.finished.append


def abort_when_the_message_goes(machine):
    """The user answers the message, then aborts before the next try"""
    shown = machine.context.on_message_changed

    def changed(message):
        shown(message)
        if message in (None, UserMessageType.NONE) and machine.user.messages:
            machine.context.should_abort_mixing = True
    machine.context.on_message_changed = changed


def test_an_abort_while_adding_ice_still_goes_home(machine):
    order(machine, ice=True)
    machine.fake.script("Crush", "ACK Crush", f"ERROR Crush {ErrorType.INGREDIENT_EMPTY.value} 40")
    abort_when_the_message_goes(machine)
    assert machine.state.update() is IdleState
    assert machine.sent("Crush") == ["Crush 100"]
    assert machine.sent("Move") == ["Move 0"]
    assert machine.finished == []


def test_an_abort_while_adding_a_straw_ends_the_drink(machine):
    order(machine, straw=True)
    machine.fake.script("Straw", "ACK Straw", f"ERROR Straw {ErrorType.STRAWS_EMPTY.value} 0")
    abort_when_the_message_goes(machine)
    assert machine.state.update() is IdleState
    assert machine.sent("Straw") == ["Straw"]
    assert machine.finished == []


@pytest.mark.parametrize("answer, straws", [(UserInputType.YES, 2), (UserInputType.NO, 1)])
def test_a_straw_is_tried_again_only_when_the_user_wants(machine, answer, straws):
    order(machine, straw=True)
    machine.user.answer = answer
    machine.fake.script("Straw", "ACK Straw", f"ERROR Straw {ErrorType.STRAWS_EMPTY.value} 0")
    assert machine.state.update() is IdleState
    assert len(machine.sent("Straw")) == straws
    assert len(machine.finished) == 1


def test_mixing_waits_one_second_before_and_four_after(machine, monkeypatch):
    order(machine)
    delays = []
    monkeypatch.setattr(MixingState, "_delay_and_keep_communicating",
                        lambda self, seconds: delays.append(seconds))
    machine.state.update()
    assert delays == [1, 4]


def test_straw_state_waits_for_the_answer(machine):
    machine.fake.set_result_for_getter("HasGlas", 1)
    machine.fake.script("Straw", "ACK Straw", f"ERROR Straw {ErrorType.STRAWS_EMPTY.value} 0")
    straw = make_state(machine, StrawState)
    machine.user.answer = UserInputType.NO
    assert straw.update() is IdleState


# --- the run loop --------------------------------------------------------------

class StoppingState:
    """Stands in for a state: stays put and stops the loop after a few rounds"""
    created = []

    def __init__(self, config, ports, mainboard, context):
        self.context = context
        self.rounds = 0
        StoppingState.created.append(self)

    def on_enter(self):
        pass

    def on_exit(self):
        pass

    def update(self):
        self.rounds += 1
        if self.rounds >= 3:
            self.context.should_stop_statemachine = True
        return None


def test_a_reconnect_is_done_once(machine, monkeypatch):
    from barbot.logic.core import barbot as barbot_module
    StoppingState.created = []
    monkeypatch.setattr(barbot_module, "ConnectingState", StoppingState)
    # the first state is a ConnectingState too
    bot = BarBot(machine.state._config, machine.state._ports, machine.board)
    bot.reconnect()
    bot.run()
    # the first state, then one new ConnectingState, which ran until the stop
    assert [state.rounds for state in StoppingState.created] == [1, 3]
    assert bot._should_reconnect is False


@pytest.mark.parametrize("result, weight", [
    (CommunicationResult(ErrorType.NONE, ["12.5"]), 12.5),
    (CommunicationResult(ErrorType.NONE, []), None),
    (CommunicationResult(ErrorType.COMM_ERROR, ["3"]), None),
])
def test_the_weight_is_none_without_a_value(machine, result, weight):
    bot = BarBot(machine.state._config, machine.state._ports, machine.board)
    weights = []
    bot.get_weight(weights.append)

    class Board:
        do = set = None

        def get(self, command):
            assert command == "GetWeight"
            return result
    bot._context.get_next_idle_task().execute(Board())
    assert weights == [weight]


@pytest.mark.parametrize("answer, crushes", [
    (UserInputType.YES, ["Crush 100", "Crush 40"]),
    (UserInputType.NO, ["Crush 100"]),
])
def test_ice_is_tried_again_with_what_is_left(machine, answer, crushes):
    order(machine, ice=True)
    machine.user.answer = answer
    machine.fake.script("Crush", "ACK Crush", f"ERROR Crush {ErrorType.INGREDIENT_EMPTY.value} 40")
    assert machine.state.update() is IdleState
    assert machine.sent("Crush") == crushes
    assert machine.sent("Move") == ["Move 0"]
    assert len(machine.finished) == 1


def test_a_development_build_fails_when_the_board_does_not_come_back(machine, update, clock, monkeypatch):
    """Without a version to compare, only the reconnect tells whether it worked"""
    monkeypatch.setattr(states, "FIRMWARE_RECONNECT_TIMEOUT_SEC", 3)
    machine.context.firmware_to_install = BundledFirmware(machine.context.firmware_to_install.path)
    BoardThatDoesNotComeBack(machine, clock)
    assert update.update() is ConnectingState
    assert machine.user.messages == [UserMessageType.FIRMWARE_UPDATE_FAILED]
