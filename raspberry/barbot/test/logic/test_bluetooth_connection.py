"""How MainboardConnectionBluetooth splits received bytes into lines (B-024)."""
import socket

import pytest

from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import ErrorType
from barbot.logic.communication.connection import bluetooth
from barbot.logic.communication.connection.bluetooth import MainboardConnectionBluetooth


class ChunkSocket:
    """Fake RFCOMM socket that returns the given chunks one per recv(), then times out."""

    def __init__(self, *chunks: bytes):
        self.chunks = list(chunks)
        self.sent: list[bytes] = []

    def recv(self, _size: int) -> bytes:
        if not self.chunks:
            raise socket.timeout("timed out")
        return self.chunks.pop(0)

    def sendall(self, data: bytes):
        self.sent.append(data)

    def close(self):
        pass


def connection_with(*chunks: bytes) -> MainboardConnectionBluetooth:
    connection = MainboardConnectionBluetooth()
    connection._conn = ChunkSocket(*chunks)
    connection._is_connected = True
    return connection


def read_all(connection: MainboardConnectionBluetooth) -> list:
    lines = []
    while (line := connection.read_line()) is not None:
        lines.append(line)
    return lines


def test_lines_of_one_chunk_are_returned_one_by_one():
    connection = connection_with(b"ACK Draft\r\nDONE Draft\r\n")
    assert read_all(connection) == ["ACK Draft", "DONE Draft"]


def test_a_line_split_across_chunks_is_joined():
    connection = connection_with(b"AC", b"K GetWei", b"ght 312\r", b"\n")
    assert read_all(connection) == ["ACK GetWeight 312"]


def test_the_start_of_the_next_line_is_kept():
    connection = connection_with(b"ACK Draft\r\nDO", b"NE Draft\r\n")
    assert read_all(connection) == ["ACK Draft", "DONE Draft"]


def test_stale_heartbeats_are_skipped_but_never_an_answer():
    connection = connection_with(
        b"STATUS IDLE\r\nSTATUS IDLE\r\nSTATUS IDLE\r\nACK IsIdle 1\r\nSTATUS IDLE\r\n")
    assert read_all(connection) == ["ACK IsIdle 1", "STATUS IDLE"]


def test_only_the_newest_of_many_heartbeats_is_returned():
    connection = connection_with(b"STATUS IDLE\r\n" * 50)
    assert read_all(connection) == ["STATUS IDLE"]


def test_heartbeat_without_a_newer_line_is_returned():
    connection = connection_with(b"STATUS Draft\r\nDONE ", b"Draft\r\n")
    assert read_all(connection) == ["STATUS Draft", "DONE Draft"]


def test_empty_lines_are_skipped():
    connection = connection_with(b"\r\n\r\nACK SetLED\r\n\n")
    assert read_all(connection) == ["ACK SetLED"]


def test_a_timeout_reports_the_connection_as_lost():
    connection = connection_with()
    assert connection.read_line() is None
    assert not connection.is_connected


def test_peer_closing_reports_the_connection_as_lost():
    connection = connection_with(b"")
    assert connection.read_line() is None
    assert not connection.is_connected


def test_endless_garbage_is_discarded(monkeypatch):
    monkeypatch.setattr(bluetooth, "MAX_LINE_LENGTH", 10)
    connection = connection_with(b"x" * 8, b"x" * 8, b"ACK SetLED\r\n")
    assert connection.read_line() == ""
    assert connection.read_line() == "ACK SetLED"


def test_disconnect_drops_buffered_lines():
    connection = connection_with(b"ACK Draft\r\nDONE Draft\r\n")
    assert connection.read_line() == "ACK Draft"
    connection.disconnect()
    connection._conn = ChunkSocket(b"STATUS IDLE\r\n")
    connection._is_connected = True
    assert connection.read_line() == "STATUS IDLE"


@pytest.mark.parametrize("chunks", [
    [b"ACK Draft\r\nDONE Draft\r\n"],
    [b"ACK Draft\r\nSTATUS Draft\r\nSTATUS Draft\r\nDONE Draft\r\n"],
    [b"ACK Dr", b"aft\r\nSTATUS Draft\r\n", b"DONE Draft\r\n"],
], ids=["ack_and_done", "with_heartbeats", "split"])
def test_draft_runs_once_whatever_the_chunking(chunks):
    connection = connection_with(*chunks)
    result = Mainboard(connection).do("Draft", 0, 50)
    assert result.error == ErrorType.NONE
    assert connection._conn.sent == [b"Draft 0 50\r\n"]


def test_idle_polling_does_not_fall_behind():
    """While idle the Pi polls IsIdle and heartbeats arrive in between. The
    answer must always be the reply to the current poll."""
    chunks = []
    for _ in range(20):
        chunks.append(b"STATUS IDLE\r\n" * 3 + b"ACK IsIdle 1\r\n" + b"STATUS IDLE\r\n" * 2)
    connection = connection_with(*chunks)
    mainboard = Mainboard(connection)
    for _ in range(20):
        result = mainboard.get("IsIdle")
        assert result.error == ErrorType.NONE
        assert result.return_parameters == ["1"]
    assert len(connection._conn.sent) == 20


def test_a_heartbeat_before_an_incomplete_line_is_returned():
    connection = connection_with(b"STATUS IDLE\r\nACK Get", b"Weight 3\r\n")
    assert read_all(connection) == ["STATUS IDLE", "ACK GetWeight 3"]


def test_bytes_that_are_not_utf8_do_not_break_the_line():
    connection = connection_with(b"ACK \xff\xfe Draft\r\nDONE Draft\r\n")
    assert read_all(connection) == ["ACK �� Draft", "DONE Draft"]


def test_a_line_of_the_maximum_length_is_kept(monkeypatch):
    monkeypatch.setattr(bluetooth, "MAX_LINE_LENGTH", 10)
    connection = connection_with(b"ACK Draft ", b"1\r\n")
    assert connection.read_line() == "ACK Draft 1"


def test_lost_connections_report_false():
    for connection in (connection_with(), connection_with(b"")):
        assert connection.read_line() is None
        assert connection.is_connected is False
    unconnected = MainboardConnectionBluetooth()
    unconnected._is_connected = True
    assert unconnected.read_line() is None
    assert unconnected.is_connected is False


def test_disconnect_closes_the_socket():
    closed = []
    connection = connection_with()
    connection._conn.close = lambda: closed.append(True)
    connection.disconnect()
    assert closed == [True]
    assert connection.is_connected is False
    connection.disconnect()     # a second time does nothing
    assert closed == [True]


def test_a_new_connection_is_not_connected():
    assert MainboardConnectionBluetooth().is_connected is False
