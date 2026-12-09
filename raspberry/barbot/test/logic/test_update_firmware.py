"""Mainboard.update_firmware (B-038): the image goes in chunks, each after the
board acknowledged the previous one. The transcripts in
protocol/transcripts/firmware_update.yaml pin the wire format; these tests
cover what they can't: several chunks, progress and the ways it can break."""
import pytest

from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import Command, ErrorType
from barbot.logic.communication.connection.base import MainboardConnection
from barbot.logic.communication.connection.bluetooth import MainboardConnectionBluetooth
from barbot.logic.communication.connection.mockup import (
    DISCONNECT, NO_ANSWER, InstantClock, MainboardConnectionMockup,
)
from barbot.logic.communication.mainboard import MAX_UNEXPECTED_LINES
from barbot.logic.communication.protocol_spec import (
    FIRMWARE_UPDATE_CHUNK_SIZE, FIRMWARE_UPDATE_RECEIVE_BUFFER,
)

CHUNK = FIRMWARE_UPDATE_CHUNK_SIZE
IMAGE = bytes(i % 256 for i in range(2 * CHUNK)) + b"\nlast bytes"


@pytest.fixture(name="fake")
def fixture_fake():
    return MainboardConnectionMockup(clock=InstantClock())


@pytest.fixture(name="board")
def fixture_board(fake):
    return Mainboard(fake)


def test_the_image_arrives_in_chunks_with_progress(fake, board):
    progress = []
    result = board.update_firmware(IMAGE, lambda sent, total: progress.append((sent, total)))
    assert result.error == ErrorType.NONE
    assert fake.sent_lines == [f"UpdateFirmware {len(IMAGE)}"]
    assert fake.updated_image == IMAGE
    assert progress == [(CHUNK, len(IMAGE)), (2 * CHUNK, len(IMAGE)), (len(IMAGE), len(IMAGE))]


def test_the_board_restarts_into_the_new_version(fake, board):
    fake.firmware_version_after_update = 40800
    assert board.update_firmware(b"image").was_successful
    # the restart breaks the connection, the Pi connects again
    assert fake.read_line() is None
    assert not board.is_connected
    assert board.connect(fake.find_bar_bot())
    assert str(board.firmware_version) == "v4.8.0"


def test_the_version_stays_without_a_new_one(fake, board):
    fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, 40600)
    assert board.update_firmware(b"image").was_successful
    assert board.connect(fake.find_bar_bot())
    assert str(board.firmware_version) == "v4.6.0"


def test_a_refused_command_is_not_sent_again(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "NAK UpdateFirmware")
    result = board.update_firmware(b"image")
    assert result.error == ErrorType.NACK_RECEIVED
    assert fake.sent_lines == ["UpdateFirmware 5"]
    assert fake.sent_data == b""


def test_an_error_during_the_transfer_ends_it(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", "STATUS UpdateFirmware",
                "ERROR UpdateFirmware 44 9")
    progress = []
    result = board.update_firmware(IMAGE, lambda sent, total: progress.append(sent))
    assert result.error == ErrorType.FIRMWARE_UPDATE_FAILED
    assert result.return_parameters == ["9"]
    assert fake.sent_data == IMAGE[:CHUNK]
    assert progress == []


def test_a_wrong_byte_count_ends_it(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", "ACK UpdateFirmware 4")
    assert board.update_firmware(b"image").error == ErrorType.WRONG_ANSWER


def test_a_lost_connection_ends_it(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", DISCONNECT)
    assert board.update_firmware(b"image").error == ErrorType.COMM_ERROR


def test_too_many_unexpected_lines_end_it(fake, board):
    noise = ["ACK SetSpeed", "garbage", NO_ANSWER] * MAX_UNEXPECTED_LINES
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", *noise)
    assert board.update_firmware(b"image").error == ErrorType.WRONG_ANSWER


def test_unexpected_lines_are_skipped(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", "STATUS IDLE", NO_ANSWER,
                "ACK UpdateFirmware 5", "STATUS UpdateFirmware", "DONE UpdateFirmware")
    assert board.update_firmware(b"image").was_successful


def test_a_failed_send_ends_it(board):
    class BrokenData(MainboardConnectionMockup):
        def send_data(self, data: bytes):
            raise OSError("connection reset")

    board = Mainboard(BrokenData(clock=InstantClock()))
    assert board.update_firmware(b"image").error == ErrorType.SEND_FAILED


def test_data_outside_an_update_is_only_recorded(fake):
    fake.send_data(b"abc")
    assert fake.sent_data == b"abc"
    assert fake.updated_image is None


def test_bytes_beyond_the_announced_size_are_ignored(fake):
    fake.send("UpdateFirmware 2")
    assert fake.read_line() == "ACK UpdateFirmware"
    fake.send_data(b"abcd")
    assert fake.read_line() == "ACK UpdateFirmware 2"
    assert fake.read_line() == "DONE UpdateFirmware"
    assert fake.updated_image == b"ab"


def test_the_board_reports_status_while_waiting_for_data(fake):
    fake.send("UpdateFirmware 2")
    assert fake.read_line() == "ACK UpdateFirmware"
    assert fake.read_line() == "STATUS UpdateFirmware"


def test_bluetooth_sends_the_data_as_it_is():
    sent = []

    class Socket:
        def sendall(self, data: bytes):
            sent.append(data)

    connection = MainboardConnectionBluetooth()
    connection.send_data(b"ignored without a connection")
    connection._conn = Socket()
    connection.send_data(b"\x00\r\n.")
    assert sent == [b"\x00\r\n."]


def test_a_connection_without_raw_data_refuses_it():
    class LinesOnly(MainboardConnection):
        find_bar_bot = connect = disconnect = read_line = send = lambda *args: None
        is_connected = True

    with pytest.raises(NotImplementedError):
        LinesOnly().send_data(b"abc")


def test_an_invalid_version_counts_as_no_answer(fake, board):
    fake.script(Command.GET_FIRMWARE_VERSION, "ACK GetFirmwareVersion 4.8")
    assert not board.read_firmware_version()
    assert str(board.firmware_version) == "v0.0.0"


def test_the_board_drops_what_does_not_fit_in_its_receive_buffer(fake):
    """Sending the image without waiting for the ACKs loses bytes, as it did on
    the machine with chunks of 4096 bytes (B-038)"""
    fake.send("UpdateFirmware 4096")
    assert fake.read_line() == "ACK UpdateFirmware"
    fake.send_data(bytes(4096))
    assert fake.read_line() == f"ACK UpdateFirmware {CHUNK}"
    assert fake.read_line() == "STATUS UpdateFirmware"
    fake.send_data(bytes(4096))
    # only what fit after the acknowledged bytes arrived
    assert len(fake._update_received) == CHUNK + FIRMWARE_UPDATE_RECEIVE_BUFFER


def test_a_chunk_fits_in_the_receive_buffer():
    assert FIRMWARE_UPDATE_CHUNK_SIZE < FIRMWARE_UPDATE_RECEIVE_BUFFER


# --- limits (found by mutation testing, B-023) --------------------------------

def test_unexpected_lines_up_to_the_limit_are_skipped_while_sending(fake, board):
    noise = ["hello"] * (MAX_UNEXPECTED_LINES - 1)
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", *noise, "STATUS UpdateFirmware", *noise,
                "ACK UpdateFirmware 5", "DONE UpdateFirmware")
    assert board.update_firmware(b"image").was_successful


def test_unexpected_lines_at_the_limit_end_the_update(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", *["hello"] * MAX_UNEXPECTED_LINES,
                "ACK UpdateFirmware 5", "DONE UpdateFirmware")
    assert board.update_firmware(b"image").error == ErrorType.WRONG_ANSWER


def test_a_count_without_bytes_is_unexpected(fake, board):
    """'ACK UpdateFirmware' without a count is skipped, not read as the count"""
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", "ACK UpdateFirmware",
                "ACK UpdateFirmware 5", "DONE UpdateFirmware")
    assert board.update_firmware(b"image").was_successful


def test_a_count_for_another_command_is_unexpected(fake, board):
    fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", "ACK GetWeight 5",
                "ACK UpdateFirmware 5", "DONE UpdateFirmware")
    assert board.update_firmware(b"image").was_successful
