"""Loading and replaying the protocol transcripts in protocol/transcripts/.

The transcripts pin the wire protocol of the mainboard firmware v4.6.0, see
protocol/transcripts/README.md. A replay plays the mainboard's side: it checks
every line the Pi sends against the next `pi` step and answers with the
`board` steps. A `pi_data` step is raw data the Pi sends without a line
ending (UpdateFirmware's image).
"""
import threading
from pathlib import Path
from typing import List, Optional

import yaml

from barbot.logic.communication.connection.base import MainboardConnection

def find_repo_root(start: Path) -> Path:
    """The repository's root: the nearest folder above start that has protocol/protocol.yaml.
    Searched, not counted, because mutmut runs the tests from a copy in raspberry/mutants/ (B-023)."""
    for folder in start.resolve().parents:
        if (folder / "protocol" / "protocol.yaml").is_file():
            return folder
    raise FileNotFoundError(f"no protocol/protocol.yaml above {start}")


REPO_ROOT = find_repo_root(Path(__file__))
TRANSCRIPTS_DIR = REPO_ROOT / "protocol" / "transcripts"
MAINBOARD_FIRMWARE_DIR = REPO_ROOT / "firmware" / "mainboard"

# how long a replay waits for the other side before reporting a hang
WAIT_TIMEOUT_SEC = 2


def load_cases() -> List[dict]:
    """All cases of all transcript files, each with its file name added"""
    cases = []
    for path in sorted(TRANSCRIPTS_DIR.glob("*.yaml")):
        with open(path, encoding="utf-8") as file:
            for case in yaml.safe_load(file) or []:
                case["file"] = path.name
                cases.append(case)
    return cases


def sent_line(step: dict) -> Optional[str]:
    """The line of a `pi` step without line ending, None for other steps"""
    if "pi" in step:
        return str(step["pi"])
    if "pi_raw" in step:
        return step["pi_raw"].rstrip("\r\n")
    return None


class Replay:
    """The mainboard side of one transcript, shared by the reading and the sending thread"""

    def __init__(self, exchange: List[dict]):
        self.steps = exchange
        self.position = 0
        self.errors: List[str] = []
        self.waiting_for_pi = False
        self._data_received = b""
        self._condition = threading.Condition()

    @property
    def finished(self) -> bool:
        """All steps have been played"""
        return self.position >= len(self.steps)

    def _describe(self, index: int) -> str:
        return f"step {index} {self.steps[index]!r}" if index < len(self.steps) else "end of transcript"

    def receive_from_pi(self, line: str):
        """The Pi sent a line (without line ending)"""
        with self._condition:
            if self.finished:
                self.errors.append(f"Pi sent {line!r} after the end of the transcript")
            elif "board" in self.steps[self.position]:
                self.errors.append(
                    f"Pi sent {line!r}, expected the board to send {self._describe(self.position)}")
            else:
                expected = sent_line(self.steps[self.position])
                if line != expected:
                    self.errors.append(f"Pi sent {line!r}, expected {expected!r} at step {self.position}")
                self.position += 1
            self._condition.notify_all()

    def expects_data(self) -> bool:
        """The next step is raw data from the Pi"""
        with self._condition:
            return not self.finished and "pi_data" in self.steps[self.position]

    def receive_data_from_pi(self, data: bytes):
        """The Pi sent raw data; a `pi_data` step may arrive in several parts"""
        with self._condition:
            if not self.expects_data():
                self.errors.append(f"Pi sent data {data!r}, expected {self._describe(self.position)}")
            else:
                expected = str(self.steps[self.position]["pi_data"]).encode("utf-8")
                self._data_received += data
                if not expected.startswith(self._data_received):
                    self.errors.append(f"Pi sent data {self._data_received!r}, expected {expected!r} "
                                       f"at step {self.position}")
                    self._data_received = b""
                    self.position += 1
                elif self._data_received == expected:
                    self._data_received = b""
                    self.position += 1
            self._condition.notify_all()

    def send_to_pi(self) -> Optional[str]:
        """The next line the board sends, waiting while the transcript expects the Pi to send first"""
        with self._condition:
            while not self.finished and "board" not in self.steps[self.position]:
                self.waiting_for_pi = True
                self._condition.notify_all()
                if not self._condition.wait(WAIT_TIMEOUT_SEC):
                    self.errors.append(f"Pi read a line, but {self._describe(self.position)} expects the Pi to send")
                    self.waiting_for_pi = False
                    return None
            self.waiting_for_pi = False
            if self.finished:
                self.errors.append("Pi read a line after the end of the transcript")
                return None
            line = str(self.steps[self.position]["board"])
            self.position += 1
            return line

    def wait_until_reader_waits_at(self, index: int) -> bool:
        """Wait until the reading thread is blocked on the `pi` step at index"""
        with self._condition:
            return self._condition.wait_for(
                lambda: self.position == index and self.waiting_for_pi, WAIT_TIMEOUT_SEC)


class ReplayConnection(MainboardConnection):
    """Line level: replaces MainboardConnectionBluetooth below Mainboard"""

    def __init__(self, replay: Replay):
        self.replay = replay

    @staticmethod
    def find_bar_bot() -> str:
        return "00:00:00:00:00:00"

    def connect(self, identifier: str = "") -> bool:
        return True

    def disconnect(self):
        pass

    def read_line(self) -> Optional[str]:
        return self.replay.send_to_pi()

    @property
    def is_connected(self) -> bool:
        return True

    def send(self, line: str):
        self.replay.receive_from_pi(line)

    def send_data(self, data: bytes):
        self.replay.receive_data_from_pi(data)


class ReplaySocket:
    """Byte level: replaces the RFCOMM socket inside MainboardConnectionBluetooth.
    Every board line arrives as its own chunk, as it does when lines are
    sent at least a few milliseconds apart."""

    def __init__(self, replay: Replay):
        self.replay = replay

    def sendall(self, data: bytes):
        if self.replay.expects_data():
            self.replay.receive_data_from_pi(data)
            return
        text = data.decode("utf-8")
        if not text.endswith("\r\n"):
            self.replay.errors.append(f"Pi sent {text!r} without \\r\\n line ending")
        self.replay.receive_from_pi(text[:-2] if text.endswith("\r\n") else text)

    def recv(self, _size: int) -> bytes:
        line = self.replay.send_to_pi()
        if line is None:
            raise TimeoutError("transcript has no more board lines")
        return f"{line}\r\n".encode("utf-8")

    def close(self):
        pass
