"""GetFirmwareCommit (B-042): a development build reports v99.99.99, so the Pi
also asks it for the commit it was built from. The transcripts pin the wire
format (get_firmware_commit*, connect_development_build, connect_release_v4_6_0)."""
import logging

import pytest

from barbot.logic.communication import Command, Mainboard
from barbot.logic.communication.common import FIRMWARE_COMMIT_HEX_DIGITS, decode_firmware_commit
from barbot.logic.communication.connection.mockup import InstantClock, MainboardConnectionMockup

DEVELOPMENT = 999999


@pytest.mark.parametrize("value, commit", [
    (0x1a2b3c4, "1a2b3c4"),
    (0xfffffff, "fffffff"),
    (0x123, "0000123"),     # leading zeros of the hash stay
    (1, "0000001"),         # the smallest commit is still one
    (0, None),              # a build without a commit
    (-5, None),
])
def test_decode(value, commit):
    assert decode_firmware_commit(value) == commit


def test_seven_digits_fit_the_boards_long():
    assert FIRMWARE_COMMIT_HEX_DIGITS == 7
    assert 16 ** FIRMWARE_COMMIT_HEX_DIGITS - 1 < 2 ** 31


def connect(version, *commit_answers, commit=None):
    fake = MainboardConnectionMockup(clock=InstantClock())
    fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, version)
    if commit is not None:
        fake.set_result_for_getter(Command.GET_FIRMWARE_COMMIT, commit)
    for answers in commit_answers:
        fake.script(Command.GET_FIRMWARE_COMMIT, *answers)
    board = Mainboard(fake)
    assert board.connect(fake.find_bar_bot())
    return board, fake


def test_a_development_build_reports_its_commit():
    board, _ = connect(DEVELOPMENT, commit=0x1a2b3c4)
    assert board.firmware_commit == "1a2b3c4"


def test_a_release_is_not_asked():
    board, fake = connect(40700, commit=0x1a2b3c4)
    assert board.firmware_commit is None
    assert Command.GET_FIRMWARE_COMMIT not in fake.command_history


def test_an_invalid_answer_is_an_unknown_commit(caplog):
    with caplog.at_level(logging.WARNING):
        board, _ = connect(DEVELOPMENT, [f"ACK {Command.GET_FIRMWARE_COMMIT} abc"])
    assert board.firmware_commit is None
    assert "Invalid firmware commit" in caplog.text


def test_the_commit_is_forgotten_when_the_board_no_longer_answers():
    board, fake = connect(DEVELOPMENT, commit=0x1a2b3c4)
    for _ in range(3):
        fake.script(Command.GET_FIRMWARE_VERSION, f"NAK {Command.GET_FIRMWARE_VERSION}")
    assert not board.read_firmware_version()
    assert board.firmware_commit is None
