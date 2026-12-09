"""Mockups for testing and demo"""

import time
from collections import deque
from typing import Callable, Optional

from .base import MainboardConnection
from ..common import ABORT, COMMANDS, BoardType, Command
from ..protocol_spec import FIRMWARE_UPDATE_CHUNK_SIZE, FIRMWARE_UPDATE_RECEIVE_BUFFER


# script items besides answer lines (see MainboardConnectionMockup.script)
NO_ANSWER = "<no answer>"
DISCONNECT = "<disconnect>"
# repeat the previous line (a heartbeat) until the Pi sends its next line
HOLD = "<hold>"
# real time a held read takes, so a held board doesn't spin the CPU
_HOLD_SECONDS = 0.001


def _accepted_by_the_firmware(line_items: list[str]) -> bool:
    """Whether the firmware accepts a command's parameters, from the protocol
    spec: their count (where it checks it) and each value's range. Like the
    firmware's atoi, a parameter that isn't a number counts as 0."""
    spec = COMMANDS.get(line_items[0])
    if spec is None:
        return True
    parameters = line_items[1:]
    if spec.checks_parameter_count and len(parameters) != len(spec.parameters):
        return False
    for parameter, text in zip(spec.parameters, parameters):
        try:
            value = int(text)
        except ValueError:
            value = 0
        if not parameter.accepts(value):
            return False
    return True


class RealClock:
    """Wall-clock time, so the mockup answers as slowly as the real mainboard."""

    def time(self) -> float:
        """Current time in seconds."""
        return time.time()

    def sleep(self, seconds: float):
        """Wait in real time."""
        time.sleep(seconds)


class InstantClock:
    """Simulated time for tests: sleep() only advances time(), nothing waits.

    The mockup still answers as if every command took its duration, but a test
    runs through it at once. Only the bot thread should call sleep().
    """

    def __init__(self, start: float = 0.0):
        self._now = start

    def time(self) -> float:
        """Simulated time in seconds."""
        return self._now

    def sleep(self, seconds: float):
        """Advance the simulated time without waiting."""
        self._now += max(0.0, seconds)


class MainboardConnectionMockup(MainboardConnection):
    """Mockup class for MainboardConnection.
    It executes delays instead of actual communication.
    The result of a GET command can be set.
    Pass clock=InstantClock() in tests to skip the delays; the default waits
    in real time, as barbot-demo needs.
    Tests can script the answers to a command with script() (B-018).
    """
    def __init__(self, clock: RealClock | InstantClock | None = None):
        self.clock = clock if clock is not None else RealClock()
        self._scripts: dict[str, deque] = {}
        self._scripted_lines: deque = deque()
        self._last_scripted_line: Optional[str] = None
        self._connected = True
        self.sent_lines: list[str] = []
        # called at the start of every read_line(), e.g. to play the user
        self.on_read_line: Optional[Callable[[], None]] = None
        self._last_line_sent = None
        self._current_command = None
        self._last_received_time = None
        self._current_command_type = None
        self._command_history = []
        self._was_ack_sent = False
        # make sure to return a connected balance
        self._getter_results = {
            Command.GET_CONNECTED_BOARDS: 1 << BoardType.BALANCE.value
        }
        self.duration_DO = 0.5
        self.duration_SET = 0.1
        self.duration_GET = 0.1
        self.time_since_last_command_sent = 0
        # every command of the protocol spec: [type, parameter count]
        self.commands = {name: [spec.type.upper(), len(spec.parameters)] for name, spec in COMMANDS.items()}
        self.commands[ABORT] = ["DO", 0]
        # lines refused like the firmware does (wrong parameter count or a value
        # outside the spec's range, B-032): a test sees here that the Pi sent one
        self.refused_lines: list[str] = []
        # UpdateFirmware (B-038): every raw byte sent, the image of the last
        # successful update, and the GetFirmwareVersion value the board reports
        # after restarting into it (None: unchanged)
        self.sent_data = bytearray()
        self.updated_image: Optional[bytes] = None
        self.firmware_version_after_update: Optional[int] = None
        self._update_size = 0
        self._update_received = bytearray()
        self._update_acks: deque = deque()
        # bytes the Pi has read an ACK for, the rest waits in the receive buffer
        self._update_acknowledged = 0
        self._restarting = False

    @property
    def command_history(self):
        """List of commands that have been sent"""
        return self._command_history

    def clear_command_history(self):
        """Clear the list of commands that have been sent"""
        self._command_history = []

    def script(self, command: str, *answers: str):
        """Answer the next send of `command` with exactly these lines instead of
        the normal behaviour. Each call scripts one more send of the command.
        Besides lines (any text: NAK, ERROR with any code, garbage, heartbeats),
        an answer can be NO_ANSWER (read_line() returns None, still connected),
        DISCONNECT (the connection is lost) or HOLD (repeat the previous line
        until the Pi sends its next line, e.g. ABORT, then go on with the
        script). After the scripted lines the fake answers "STATUS IDLE" like
        an idle board."""
        assert command in self.commands, f"unknown command {command}"
        self._scripts.setdefault(command, deque()).append(list(answers))

    def set_result_for_getter(self, getter_command: str, value:int):
        """Set the result that the next call of a get command should return"""
        self._getter_results[getter_command] = int(value)


    @staticmethod
    def find_bar_bot() -> str:
        """Returns an identifier that can be used by the connect() method"""
        # the address must have the connect length of a mac address
        return '00:00:00:00:00:00'

    def connect(self, identifier: str = "") -> bool:
        """Connect, return true if successful"""
        self._connected = True
        self._restarting = False
        return self.is_connected

    def disconnect(self):
        pass

    def read_line(self) -> Optional[str]:
        if self.on_read_line is not None:
            self.on_read_line()
        if not self._connected:
            return None
        if self._restarting:
            # the board restarts into the new firmware: the connection breaks
            self._restarting = False
            self._connected = False
            return None
        if self._scripted_lines:
            if self._scripted_lines[0] == HOLD:
                time.sleep(_HOLD_SECONDS)
                return self._last_scripted_line
            line = self._scripted_lines.popleft()
            if line == NO_ANSWER:
                return None
            if line == DISCONNECT:
                self._connected = False
                self._scripted_lines.clear()
                return None
            self._last_scripted_line = line
            return line
        if self._current_command is None:
            return "STATUS IDLE"
        self.time_since_last_command_sent = self.clock.time() - self._last_received_time
        if self._current_command == Command.UPDATE_FIRMWARE:
            return self._handle_update_firmware()
        if self._current_command_type == "DO":
            return self._handle_DO_command()
        elif self._current_command_type == "GET":
            return self._handle_GET_command()
        else:
            return self._handle_SET_command()

    def _handle_DO_command(self):
        time_left_for_command = self.duration_DO - self.time_since_last_command_sent
        time_left_for_command = max(0, time_left_for_command)
        if not self._was_ack_sent:
            self._was_ack_sent = True
            return f"ACK {self._current_command}"
        if time_left_for_command > 0.3:
            self.clock.sleep(0.3)
            return f"STATUS {self._current_command}"
        self.clock.sleep(time_left_for_command)
        result = f"DONE {self._current_command}"
        self._current_command = None
        return result

    def _handle_update_firmware(self):
        """Answer like the firmware: ACK, an ACK with the bytes received for
        every chunk, DONE once the image is complete, then restart"""
        if not self._was_ack_sent:
            self._was_ack_sent = True
            return f"ACK {self._current_command}"
        if self._update_acks:
            self._update_acknowledged = self._update_acks.popleft()
            return f"ACK {self._current_command} {self._update_acknowledged}"
        if len(self._update_received) < self._update_size:
            self.clock.sleep(0.3)
            return f"STATUS {self._current_command}"
        self.updated_image = bytes(self._update_received)
        if self.firmware_version_after_update is not None:
            self._getter_results[Command.GET_FIRMWARE_VERSION] = self.firmware_version_after_update
        self._current_command = None
        self._restarting = True
        return f"DONE {Command.UPDATE_FIRMWARE}"

    def _handle_GET_command(self):
        if self.time_since_last_command_sent < self.duration_GET:
            self.clock.sleep(self.duration_GET - self.time_since_last_command_sent)
        result = self._getter_results[self._current_command] \
                    if self._current_command in self._getter_results \
                    else 0
        result = f"ACK {self._current_command} {result}"
        self._current_command = None
        return result

    def _handle_SET_command(self):
        if self.time_since_last_command_sent < self.duration_SET:
            self.clock.sleep(self.duration_SET - self.time_since_last_command_sent)
        result = f"ACK {self._current_command}"
        self._current_command = None
        return result

    @property
    def is_connected(self) -> bool:
        return self._connected

    def send_data(self, data: bytes):
        """Receive raw bytes; while UpdateFirmware runs, acknowledge every full
        chunk and the last byte as the firmware does. Like the board's Bluetooth
        stack, it drops what doesn't fit in the receive buffer: bytes sent
        without an acknowledgement read for them"""
        self.sent_data.extend(data)
        if self._current_command != Command.UPDATE_FIRMWARE:
            return
        room = FIRMWARE_UPDATE_RECEIVE_BUFFER - (len(self._update_received) - self._update_acknowledged)
        for byte in data[:room]:
            if len(self._update_received) >= self._update_size:
                break
            self._update_received.append(byte)
            received = len(self._update_received)
            if received % FIRMWARE_UPDATE_CHUNK_SIZE == 0 or received == self._update_size:
                self._update_acks.append(received)

    def send(self, line:str):
        self.sent_lines.append(line)
        if self._scripted_lines and self._scripted_lines[0] == HOLD:
            # the held command goes on with its script, whatever was sent
            self._scripted_lines.popleft()
            assert line.split(" ")[0] in self.commands
            return
        self._last_line_sent = line
        line_items = line.split(" ")
        self._current_command = line_items[0]
        self._last_received_time = self.clock.time()
        assert self._current_command in self.commands, f"unknown command {self._current_command}"
        self._command_history.append(self._current_command)
        self._current_command_type = self.commands[self._current_command][0]
        self._was_ack_sent = False
        script = self._scripts.get(self._current_command)
        if script:
            self._scripted_lines = deque(script.popleft())
            self._current_command = None
        elif not _accepted_by_the_firmware(line_items):
            self.refused_lines.append(line)
            self._scripted_lines = deque([f"NAK {self._current_command}"])
            self._current_command = None
        elif self._current_command == Command.UPDATE_FIRMWARE:
            self._update_size = int(line_items[1])
            self._update_received = bytearray()
            self._update_acks.clear()
            self._update_acknowledged = 0
