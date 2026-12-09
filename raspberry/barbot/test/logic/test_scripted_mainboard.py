"""Protocol error scenarios with the scriptable fake mainboard (B-018).

The fake (MainboardConnectionMockup.script) answers a command with exactly the
lines a test gives: NAK, ERROR with any code, garbage, heartbeats in between,
no answer, or a lost connection. Lines split across reads happen below this
level, in MainboardConnectionBluetooth; test_bluetooth_connection.py covers them.
"""
import logging

import pytest

from barbot.logic.communication import Command, Mainboard
from barbot.logic.communication.common import ErrorType, is_mainboard_error
from barbot.logic.communication.connection.mockup import (
    DISCONNECT, HOLD, NO_ANSWER, InstantClock, MainboardConnectionMockup,
)
from barbot.logic.communication.mainboard import MAX_RETRIES, MAX_UNEXPECTED_LINES

MAINBOARD_ERRORS = [error for error in ErrorType if is_mainboard_error(error)]


@pytest.fixture(name="fake")
def fixture_fake():
    return MainboardConnectionMockup(clock=InstantClock())


@pytest.fixture(name="board")
def fixture_board(fake):
    return Mainboard(fake)


def sent(fake, command):
    return [line for line in fake.sent_lines if line.split()[0] == command]


# --- the fake itself ---------------------------------------------------------

def test_script_answers_in_order_then_idles(fake):
    fake.script("SetSpeed", "NAK SetSpeed")
    fake.script("SetSpeed", "STATUS IDLE", "ACK SetSpeed")
    fake.send("SetSpeed 10")
    assert fake.read_line() == "NAK SetSpeed"
    assert fake.read_line() == "STATUS IDLE"
    fake.send("SetSpeed 10")
    assert fake.read_line() == "STATUS IDLE"
    assert fake.read_line() == "ACK SetSpeed"
    assert fake.read_line() == "STATUS IDLE"
    # no script left: the normal behaviour again
    fake.send("SetSpeed 10")
    assert fake.read_line() == "ACK SetSpeed"
    assert fake.sent_lines == ["SetSpeed 10"] * 3


def test_script_no_answer_and_disconnect(fake):
    fake.script("Draft", "ACK Draft", NO_ANSWER, DISCONNECT)
    fake.send("Draft 0 10")
    assert fake.read_line() == "ACK Draft"
    assert fake.read_line() is None
    assert fake.is_connected
    assert fake.read_line() is None
    assert not fake.is_connected
    assert fake.connect("00:00:00:00:00:00")
    assert fake.is_connected


def test_hold_repeats_the_last_line_until_the_pi_sends(fake):
    # a running command that only ends when the Pi sends something, e.g. ABORT
    fake.script("Draft", "ACK Draft", "STATUS Draft", HOLD, "ERROR Draft 41 0")
    fake.send("Draft 0 10")
    assert [fake.read_line() for _ in range(5)] == \
        ["ACK Draft", "STATUS Draft", "STATUS Draft", "STATUS Draft", "STATUS Draft"]
    fake.send("ABORT")
    assert fake.read_line() == "ERROR Draft 41 0"
    assert fake.read_line() == "STATUS IDLE"


def test_on_read_line_hook_runs_before_every_read(fake):
    calls = []
    fake.on_read_line = lambda: calls.append(1)
    fake.read_line()
    fake.read_line()
    assert len(calls) == 2


def test_script_rejects_unknown_commands(fake):
    with pytest.raises(AssertionError):
        fake.script("Fly", "ACK Fly")


# --- set ---------------------------------------------------------------------

def test_set_retries_after_nak(fake, board):
    fake.script("SetSpeed", "NAK SetSpeed")
    assert board.set("SetSpeed", 10).was_successful
    assert len(sent(fake, "SetSpeed")) == 2


def test_set_gives_up_after_max_retries(fake, board):
    for _ in range(MAX_RETRIES):
        fake.script("SetSpeed", "NAK SetSpeed")
    result = board.set("SetSpeed", 10)
    assert result.error == ErrorType.NACK_RECEIVED
    assert len(sent(fake, "SetSpeed")) == MAX_RETRIES


def test_set_answer_for_another_command_is_retried(fake, board):
    fake.script("SetSpeed", "ACK SetAccel")
    assert board.set("SetSpeed", 10).was_successful
    assert len(sent(fake, "SetSpeed")) == 2


def test_set_answer_for_another_command_every_time(fake, board):
    for _ in range(MAX_RETRIES):
        fake.script("SetSpeed", "ACK SetAccel")
    assert board.set("SetSpeed", 10).error == ErrorType.ANSWER_FOR_WRONG_COMMAND


@pytest.mark.parametrize("garbage", ["hello", "ACK", "DONE", "123 456", "ACKSetSpeed"])
def test_set_garbage_is_a_wrong_answer(fake, board, garbage):
    for _ in range(MAX_RETRIES):
        fake.script("SetSpeed", garbage)
    assert board.set("SetSpeed", 10).error == ErrorType.WRONG_ANSWER


def test_one_heartbeat_before_the_answer_is_skipped(fake, board):
    # it may have been sent just before the command arrived
    fake.script("SetSpeed", "STATUS IDLE", "ACK SetSpeed")
    assert board.set("SetSpeed", 10).was_successful
    assert len(sent(fake, "SetSpeed")) == 1


def test_a_second_heartbeat_counts_as_the_answer(fake, board):
    # the board answers Set and Get at once; only a board that ignores
    # commands (startup) sends two heartbeats first, so the Pi tries again
    # (transcript commands_ignored_during_startup)
    fake.script("SetSpeed", "STATUS IDLE", "STATUS IDLE")
    assert board.set("SetSpeed", 10).was_successful
    assert len(sent(fake, "SetSpeed")) == 2


def test_no_answer_is_a_communication_error(fake, board):
    for _ in range(MAX_RETRIES):
        fake.script("SetSpeed", NO_ANSWER)
    assert board.set("SetSpeed", 10).error == ErrorType.COMM_ERROR


def test_lost_connection_is_a_communication_error(fake, board):
    fake.script("SetSpeed", DISCONNECT)
    result = board.set("SetSpeed", 10)
    # the first attempt loses the connection, the others can't be sent
    assert result.error == ErrorType.SEND_FAILED
    assert len(sent(fake, "SetSpeed")) == 1


def test_lost_connection_reported_on_the_attempt(fake, board):
    fake.script("SetSpeed", DISCONNECT)
    assert board.send_command_and_read_response("SetSpeed", 10).error == ErrorType.COMM_ERROR


# --- get ---------------------------------------------------------------------

def test_get_without_value_is_retried(fake, board):
    fake.script("GetWeight", "ACK GetWeight")
    fake.script("GetWeight", "ACK GetWeight 250")
    result = board.get("GetWeight")
    assert result.was_successful and result.return_parameters == ["250"]
    assert len(sent(fake, "GetWeight")) == 2


def test_get_without_value_every_time(fake, board):
    for _ in range(MAX_RETRIES):
        fake.script("GetWeight", "ACK GetWeight")
    assert board.get("GetWeight").error == ErrorType.NO_RESULT_SENT


# --- do ----------------------------------------------------------------------

def test_do_waits_through_heartbeats(fake, board):
    fake.script("Draft", "ACK Draft", "STATUS Draft", "STATUS Draft", "DONE Draft")
    assert board.do("Draft", 0, 10).was_successful
    assert len(sent(fake, "Draft")) == 1


@pytest.mark.parametrize("error", MAINBOARD_ERRORS, ids=lambda e: e.name)
def test_do_reports_each_mainboard_error_without_retry(fake, board, error):
    fake.script("Draft", "ACK Draft", "STATUS Draft", f"ERROR Draft {error.value} 25")
    result = board.do("Draft", 0, 10)
    assert result.error == error
    assert result.return_parameters == ["25"]
    assert len(sent(fake, "Draft")) == 1


@pytest.mark.parametrize("error", MAINBOARD_ERRORS, ids=lambda e: e.name)
def test_error_as_first_answer_is_read_by_number(fake, board, error):
    fake.script("Draft", f"ERROR Draft {error.value} 25")
    result = board.do("Draft", 0, 10)
    assert result.error == error
    assert len(sent(fake, "Draft")) == 1


@pytest.mark.parametrize("line", ["ERROR Draft 99 0", "ERROR Draft x 0", "ERROR Draft"])
def test_unknown_error_code_is_a_wrong_answer(fake, board, line):
    fake.script("Draft", "ACK Draft", line)
    assert board.do("Draft", 0, 10).error == ErrorType.WRONG_ANSWER
    assert len(sent(fake, "Draft")) == 1


def test_do_retries_until_acknowledged(fake, board):
    fake.script("Draft", "NAK Draft")
    fake.script("Draft", "ACK Draft", "DONE Draft")
    assert board.do("Draft", 0, 10).was_successful
    assert len(sent(fake, "Draft")) == 2


@pytest.mark.parametrize("noise", [
    "hello", "ACK SetSpeed", "DONE Move", "STATUS IDLE", "ACK Draft", NO_ANSWER,
])
def test_noise_while_a_command_runs_does_not_send_it_again(fake, board, noise):
    # once the board acknowledged a Draft it is pumping: sending it again would
    # be ignored at best; the Pi keeps waiting for DONE or ERROR
    fake.script("Draft", "ACK Draft", "STATUS Draft", noise, "STATUS Draft", "DONE Draft")
    assert board.do("Draft", 0, 10).was_successful
    assert len(sent(fake, "Draft")) == 1


def test_endless_noise_while_a_command_runs_gives_up_without_resending(fake, board):
    fake.script("Draft", "ACK Draft", *["hello"] * 50)
    assert board.do("Draft", 0, 10).error == ErrorType.WRONG_ANSWER
    assert len(sent(fake, "Draft")) == 1


def test_lost_connection_while_a_command_runs(fake, board):
    fake.script("Draft", "ACK Draft", "STATUS Draft", DISCONNECT)
    assert board.do("Draft", 0, 10).error == ErrorType.COMM_ERROR
    assert len(sent(fake, "Draft")) == 1


# --- limits (found by mutation testing, B-023) --------------------------------

def test_unexpected_lines_up_to_the_limit_are_skipped(fake, board):
    fake.script("Draft", "ACK Draft", *["hello"] * (MAX_UNEXPECTED_LINES - 1), "DONE Draft")
    assert board.do("Draft", 0, 10).was_successful


def test_unexpected_lines_at_the_limit_end_the_command(fake, board):
    fake.script("Draft", "ACK Draft", *["hello"] * MAX_UNEXPECTED_LINES, "DONE Draft")
    assert board.do("Draft", 0, 10).error == ErrorType.WRONG_ANSWER


def test_a_heartbeat_starts_the_count_again(fake, board):
    noise = ["hello"] * (MAX_UNEXPECTED_LINES - 1)
    fake.script("Draft", "ACK Draft", *noise, "STATUS Draft", *noise, "DONE Draft")
    assert board.do("Draft", 0, 10).was_successful


@pytest.mark.parametrize("answer", ["ACK SetSpeed 1 2 3 4 5 6 7 8", "hello"])
def test_an_unknown_answer_type_is_a_wrong_answer(fake, board, answer):
    """INVALID lines and answers of a known type that the command can't get both end as WRONG_ANSWER"""
    for _ in range(MAX_RETRIES):
        fake.script("SetSpeed", answer.replace("ACK SetSpeed", "DONE SetSpeed"))
    assert board.set("SetSpeed", 10).error == ErrorType.WRONG_ANSWER


def test_connect_passes_the_address(fake, board):
    addresses = []
    original = fake.connect

    def connect(identifier):
        addresses.append(identifier)
        return original(identifier)
    fake.connect = connect
    board.connect("30:AE:A4:9C:9E:7A")
    assert addresses == ["30:AE:A4:9C:9E:7A"]


def test_idle_heartbeats_in_a_row_are_logged_once(fake, board, caplog):
    fake.script("Delay", "STATUS IDLE", "STATUS IDLE", "STATUS IDLE", "ACK Delay", "DONE Delay")
    with caplog.at_level(logging.DEBUG):
        assert board.do("Delay", 1).was_successful
    received = [r.getMessage() for r in caplog.records if r.getMessage().startswith("<-")]
    assert received == ["<- 'STATUS IDLE'", "<- 'ACK Delay'", "<- 'DONE Delay'"]


def test_is_idle_is_not_logged_as_sent(fake, board, caplog):
    with caplog.at_level(logging.DEBUG):
        board.get(Command.IS_IDLE)
        board.get(Command.HAS_GLAS)
    sent_logs = [r.getMessage() for r in caplog.records if r.getMessage().startswith("->")]
    assert sent_logs == [f"-> '{Command.HAS_GLAS}'"]


def test_idle_answers_in_a_row_are_logged_once(fake, board, caplog):
    fake.set_result_for_getter(Command.IS_IDLE, 1)
    with caplog.at_level(logging.DEBUG):
        for _ in range(3):
            board.get(Command.IS_IDLE)
        board.get(Command.HAS_GLAS)
    received = [r.getMessage() for r in caplog.records if r.getMessage().startswith("<-")]
    assert received[0] == f"<- 'ACK {Command.IS_IDLE} 1'"
    assert received[1].startswith(f"<- 'ACK {Command.HAS_GLAS}")
    assert len(received) == 2
