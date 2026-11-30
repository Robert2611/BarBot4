"""Mockups for testing and demo"""

import time
from collections import deque
from typing import Callable, Optional

from .base import MainboardConnection
from ..common import BoardType


# script items besides answer lines (see MainboardConnectionMockup.script)
NO_ANSWER = "<no answer>"
DISCONNECT = "<disconnect>"
# repeat the previous line (a heartbeat) until the Pi sends its next line
HOLD = "<hold>"
# real time a held read takes, so a held board doesn't spin the CPU
_HOLD_SECONDS = 0.001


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
            "GetConnectedBoards": 1 << BoardType.BALANCE.value
        }
        self.duration_DO = 0.5
        self.duration_SET = 0.1
        self.duration_GET = 0.1
        self.time_since_last_command_sent = 0
        self.commands = {
            "Delay": ["DO", 1],
            "Draft": ["DO", 2],
            "Crush": ["DO", 1],
            "Sugar": ["DO", 1],
            "Mix": ["DO", 1],
            "Clean": ["DO", 2],
            "Straw": ["DO", 0],
            "Home": ["DO", 0],
            "Move": ["DO", 1],

            "PlatformLED": ["SET", 1],
            "SetSpeed": ["SET", 1],
            "SetAccel": ["SET", 1],
            "SetBalanceCalibration": ["SET", 1],
            "SetBalanceOffset": ["SET", 1],
            "SetPumpPower": ["SET", 1],
            "SetLED": ["SET", 1],

            "IsIdle": ["GET", 0],
            "GetFirmwareVersion": ["GET", 0],
            "GetWeight": ["GET", 0],
            "HasGlas": ["GET", 0],
            "GetConnectedBoards": ["GET", 0],
            "ABORT": ["DO", 0],
        }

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
        return self.is_connected

    def disconnect(self):
        pass

    def read_line(self) -> Optional[str]:
        if self.on_read_line is not None:
            self.on_read_line()
        if not self._connected:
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
        assert self._current_command in self.commands
        self._command_history.append(self._current_command)
        self._current_command_type, expected_parameter_count = self.commands[self._current_command]
        assert len(line_items) == expected_parameter_count + 1
        self._was_ack_sent = False
        script = self._scripts.get(self._current_command)
        if script:
            self._scripted_lines = deque(script.popleft())
            self._current_command = None
