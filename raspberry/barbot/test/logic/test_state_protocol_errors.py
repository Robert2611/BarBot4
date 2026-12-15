"""How the drink states react to every error the mainboard link can report (B-018).

Real Mainboard and BarBotContext, the scriptable fake mainboard below them,
and a simulated user who answers the messages on the screen.
"""
import pytest

from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import ErrorType, is_mainboard_error
from barbot.logic.communication.connection.mockup import (
    DISCONNECT, InstantClock, MainboardConnectionMockup,
)
from barbot.logic.communication.mainboard import MAX_RETRIES
from barbot.logic.config import BarBotConfig, PortConfiguration, get_ingredient_by_identifier
from barbot.logic.core import BarBotContext
from barbot.logic.core.common import UserInputType, UserMessageType
from barbot.logic.core.states import MixingState
from barbot.logic.recipes.recipe import RecipeItem

GIN = get_ingredient_by_identifier("gin")
STIR = get_ingredient_by_identifier("ruehren")
SUGAR = get_ingredient_by_identifier("zucker")


class User:
    """Answers each message on the screen, as the touch screen user would"""

    def __init__(self, context: BarBotContext, answer=UserInputType.YES):
        self.context = context
        self.answer = answer
        self.messages = []
        self.notices = []
        self.reads = 0
        context.on_message_changed = self._shown
        context.on_notice = self.notices.append

    def _shown(self, message):
        if message not in (None, UserMessageType.NONE):
            self.messages.append(message)

    def act(self):
        """Called before every message the Pi reads"""
        self.reads += 1
        if self.reads > 10000:
            raise RuntimeError(f"state machine hangs, messages: {self.messages}")
        if self.context.message not in (None, UserMessageType.NONE) \
                and self.context.user_input == UserInputType.UNDEFINED:
            self.context.user_input = self.answer


class Machine:
    """MixingState on the scriptable fake mainboard"""

    def __init__(self):
        self.fake = MainboardConnectionMockup(clock=InstantClock())
        self.board = Mainboard(self.fake)
        config = BarBotConfig(load_on_init=False)
        config.sugar_dispenser_connected = True
        ports = PortConfiguration(load_on_init=False)
        ports.update({0: GIN})
        self.context = BarBotContext()
        self.user = User(self.context)
        # the user acts before every message the Pi reads, also when the
        # connection is lost and nothing reaches the fake any more
        read_message = self.board.read_message

        def read_message_after_user():
            self.user.act()
            return read_message()
        self.board.read_message = read_message_after_user
        self.state = MixingState(config, ports, self.board, self.context)

    def sent(self, command):
        return [line for line in self.fake.sent_lines if line.split()[0] == command]


@pytest.fixture(name="machine")
def fixture_machine():
    return Machine()


def draft_gin(machine, cl=2):
    return machine.state._draft_one(RecipeItem(GIN, cl))


# --- drafting: every kind of error ---------------------------------------------

# how each error is scripted on the Draft command
DRAFT_SCRIPTS = {
    ErrorType.COMM_ERROR: [["ACK Draft", "STATUS Draft", DISCONNECT]],
    ErrorType.SEND_FAILED: [[DISCONNECT]],
    ErrorType.WRONG_ANSWER: [["ACK Draft", "ERROR Draft 99 0"]],
    ErrorType.NACK_RECEIVED: [["NAK Draft"]] * MAX_RETRIES,
    ErrorType.ANSWER_FOR_WRONG_COMMAND: [["ACK Move"]] * MAX_RETRIES,
}
for _error in ErrorType:
    if is_mainboard_error(_error):
        DRAFT_SCRIPTS[_error] = [["ACK Draft", "STATUS Draft", f"ERROR Draft {_error.value} 0"]]

# what the user is shown; everything else is an unknown error
DRAFT_MESSAGES = {
    ErrorType.INGREDIENT_EMPTY: UserMessageType.INGREDIENT_EMPTY,
    ErrorType.GLAS_REMOVED: UserMessageType.GLAS_REMOVED_WHILE_DRAFTING,
}


@pytest.mark.parametrize("error", sorted(DRAFT_SCRIPTS, key=lambda e: e.value), ids=lambda e: e.name)
def test_draft_error_is_shown_and_stops_the_ingredient(machine, error):
    machine.user.answer = UserInputType.NO
    for answers in DRAFT_SCRIPTS[error]:
        machine.fake.script("Draft", *answers)
    assert draft_gin(machine) is False
    assert machine.user.messages == [DRAFT_MESSAGES.get(error, UserMessageType.UNKNOWN_ERROR)]


def test_every_error_type_is_scripted():
    assert set(DRAFT_SCRIPTS) | {ErrorType.NO_RESULT_SENT} == set(ErrorType) - {ErrorType.NONE}


def test_empty_ingredient_continues_with_what_is_left(machine):
    machine.fake.script("Draft", "ACK Draft", "ERROR Draft 33 25")
    assert draft_gin(machine) is True
    assert machine.user.messages == [UserMessageType.INGREDIENT_EMPTY]
    assert machine.sent("Draft") == ["Draft 0 20", "Draft 0 25"]


def test_user_abort_wins_over_the_aborted_error(machine):
    def abort_after_ack():
        if machine.sent("Draft"):
            machine.context.should_abort_mixing = True
    machine.fake.on_read_line = abort_after_ack  # before the user acts
    machine.fake.script("Draft", "ACK Draft", "ERROR Draft 41 0")
    assert draft_gin(machine) is False
    assert machine.user.messages == []


def test_pump_power_that_cannot_be_set_stops_before_drafting(machine):
    for _ in range(MAX_RETRIES):
        machine.fake.script("SetPumpPower", "NAK SetPumpPower")
    assert draft_gin(machine) is False
    assert machine.user.messages == [UserMessageType.UNKNOWN_ERROR]
    assert machine.sent("Draft") == []


# --- retries are invisible to the user ------------------------------------------

def test_set_retry_then_draft(machine):
    machine.fake.script("SetPumpPower", "NAK SetPumpPower")
    assert draft_gin(machine) is True
    assert len(machine.sent("SetPumpPower")) == 2
    assert machine.user.messages == []


def test_do_retry_until_acknowledged(machine):
    machine.fake.script("Draft", "NAK Draft")
    assert draft_gin(machine) is True
    assert len(machine.sent("Draft")) == 2
    assert machine.user.messages == []


def test_noise_while_drafting_does_not_draft_twice(machine):
    machine.fake.script("Draft", "ACK Draft", "STATUS Draft", "garbage", "DONE Draft")
    assert draft_gin(machine) is True
    assert len(machine.sent("Draft")) == 1


def test_get_retry_finds_the_glass(machine):
    machine.fake.script("HasGlas", "ACK HasGlas")
    machine.fake.set_result_for_getter("HasGlas", 1)
    assert machine.state._wait_for_glass() is True
    assert len(machine.sent("HasGlas")) == 2
    assert machine.user.messages == []


def test_get_without_value_asks_for_the_glass(machine):
    # NO_RESULT_SENT: the Pi can't tell whether there is a glass, so it asks
    for _ in range(MAX_RETRIES):
        machine.fake.script("HasGlas", "ACK HasGlas")
    machine.user.answer = UserInputType.NO
    assert machine.state._wait_for_glass() is False
    assert machine.user.messages == [UserMessageType.PLACE_GLAS]


# --- ice, straw, sugar, stirring ----------------------------------------------

@pytest.mark.parametrize("error, message, retry", [
    (ErrorType.INGREDIENT_EMPTY, UserMessageType.ICE_EMPTY, True),
    (ErrorType.CRUSHER_COVER_OPEN, UserMessageType.CRUSHER_COVER_OPEN, True),
    (ErrorType.CRUSHER_TIMEOUT, UserMessageType.CRUSHER_TIMEOUT, True),
    (ErrorType.GLAS_REMOVED, UserMessageType.GLAS_REMOVED_WHILE_DRAFTING, False),
    (ErrorType.I2C, UserMessageType.I2C_ERROR, False),
    (ErrorType.COMMAND_ABORTED, UserMessageType.UNKNOWN_ERROR, False),
], ids=lambda value: getattr(value, "name", str(value)))
def test_crush_errors(machine, error, message, retry):
    machine.fake.script("Crush", "ACK Crush", f"ERROR Crush {error.value} 40")
    remaining = machine.state._add_ice_once(100)
    assert machine.user.messages == [message]
    # the user said yes: only errors they can fix are tried again
    assert remaining == (40 if retry else None)


def test_crush_success(machine):
    assert machine.state._add_ice_once(100) == 0
    assert machine.sent("Crush") == ["Crush 100"]


def test_straws_empty(machine):
    machine.fake.script("Straw", "ACK Straw", f"ERROR Straw {ErrorType.STRAWS_EMPTY.value} 0")
    assert machine.state._add_straw() is False
    assert machine.state._add_straw() is True


def test_sugar_dispenser_timeout(machine):
    machine.user.answer = UserInputType.NO
    machine.fake.script("Sugar", "ACK Sugar",
                        f"ERROR Sugar {ErrorType.SUGAR_DISPENSER_TIMEOUT.value} 3")
    assert machine.state._draft_one(RecipeItem(SUGAR, 1)) is False
    assert machine.user.messages == [UserMessageType.UNKNOWN_ERROR]


def test_failed_stirring_does_not_stop_the_drink(machine):
    # the Pi ignores the result of Mix (see B-030): a drink isn't thrown
    # away because the stirrer had a problem
    machine.fake.script("Mix", "ACK Mix", f"ERROR Mix {ErrorType.MIXING_FAILED.value} 0")
    assert machine.state._draft_one(RecipeItem(STIR, 1)) is True
    assert machine.user.messages == []


# --- waiting while the connection is lost (B-035) ------------------------------

class RecordingTime:
    """Stands in for the time module in states.py and records the pauses"""

    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def lose_connection(machine):
    machine.fake.script("SetSpeed", DISCONNECT)
    machine.fake.send("SetSpeed 1")
    machine.fake.read_line()
    assert not machine.fake.is_connected


@pytest.mark.parametrize("wait", ["_wait_for_user_input", "_wait_for_glass"])
def test_waiting_pauses_while_the_connection_is_lost(machine, monkeypatch, wait):
    from barbot.logic.core import states
    clock = RecordingTime()
    monkeypatch.setattr(states, "time", clock)
    lose_connection(machine)
    machine.context.message = UserMessageType.PLACE_GLAS
    reads = []
    act = machine.user.act

    def answer_late():
        reads.append(1)
        if len(reads) >= 20:
            act()
    machine.user.act = answer_late
    getattr(machine.state, wait)()
    # no busy loop: the bot thread pauses between reads, about 0.1 s each
    pauses = [s for s in clock.sleeps if s >= 0.05]
    assert len(pauses) >= 10, clock.sleeps
