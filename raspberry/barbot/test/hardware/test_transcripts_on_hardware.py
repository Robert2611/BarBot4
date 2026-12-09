"""Replay the protocol transcripts against the real mainboard (B-028).

Skipped unless BARBOT_HARDWARE names the board: a Windows COM port (``COM4``,
from WSL or Windows) or a Bluetooth MAC address (on the Pi). See
raspberry/CLAUDE.md for how to run it.

Each case sends the transcript's Pi lines byte for byte and checks the board's
answers. What a real board can't reproduce exactly is relaxed:
- STATUS heartbeats depend on timing. They are skipped, except one directly
  before a Pi line: the replay waits for it, so ABORT goes out while the
  command really runs.
- Values that the firmware replay stubs (a weight, the connected boards, the
  weight left when a draft stops) are accepted as any number.
After each case the board must stay quiet for a moment apart from heartbeats.

The platform moves and the pumps run (dry). Cases that need a physical
situation are skipped unless it is there: glass or no glass on the platform,
an extension board. Situations the board can't report (the crusher cover
open) are declared with BARBOT_HARDWARE_SETUP, see SETUPS. Cases that need a fault (a broken I2C bus, liquid, a
board that has just been reset) are never run, see NOT_ON_HARDWARE.
Known firmware bugs are expected failures, see KNOWN_FIRMWARE_BUGS.
"""
import os
import re
import time
from typing import Optional

import pytest

from barbot.logic.communication.common import BoardType
from barbot.logic.config import BarBotConfig

from ..protocol.transcripts import load_cases, sent_line
from .board_link import BoardLink, open_board_link

HARDWARE = os.environ.get("BARBOT_HARDWARE", "")
# situations set up by hand for this run, comma separated (see SETUPS)
HARDWARE_SETUP = {name.strip() for name in os.environ.get("BARBOT_HARDWARE_SETUP", "").split(",") if name.strip()}

pytestmark = [
    pytest.mark.hardware,
    pytest.mark.skipif(not HARDWARE, reason="set BARBOT_HARDWARE to the mainboard's COM port or MAC address"),
]

# how long one board answer may take (homing from the far end takes longest)
ANSWER_TIMEOUT_SEC = 30
# how long the board must stay quiet after a case
QUIET_SEC = 1.0
# the board sends a heartbeat at least this often
HEARTBEAT_TIMEOUT_SEC = 2
# how long the startup test keeps trying to connect while the board is power-cycled
STARTUP_CONNECT_TIMEOUT_SEC = 180

NOT_ON_HARDWARE = {
    "draft_success": "needs liquid",
    "draft_last_port_and_max_weight": "needs liquid",
    "lines_ignored_while_do_runs": "needs a draft that succeeds, so liquid",
    "crush_success": "needs ice",
    "sugar_success": "needs sugar",
    "draft_balance_communication": "needs a balance that stops sending data",
    "draft_i2c_error": "needs a broken I2C bus",
    "straw_empty": "the straw board has no empty detection yet (straw/src/main.cpp always reports success)",
    "mix_failed": "needs a mixer fault",
    "crush_timeout": "needs a crusher fault",
    "sugar_timeout": "needs a sugar dispenser fault",
    "platform_led_balance_error": "needs a balance that doesn't answer",
    "get_connected_boards_i2c_error": "needs a broken I2C bus",
    "commands_ignored_during_startup": "has its own test, test_commands_ignored_during_startup_on_hardware",
    "connect_stamped_version": "describes a later release that stamps its version",
    "connect_development_build": "describes a local build without a commit, the board's build has one",
    "get_firmware_commit": "the commit depends on the build on the board",
    "get_firmware_commit_unknown": "the commit depends on the build on the board",
    "connect_legacy_firmware": "describes firmware older than v4.6.0",
    "update_firmware_success": "would write the other firmware slot and restart the board",
    "update_firmware_cannot_begin": "needs a board without an OTA slot",
    "update_firmware_image_rejected": "would write the other firmware slot",
    "update_firmware_timeout": "would write the other firmware slot",
}

# firmware bugs that make the real board differ from the transcript; strict
# xfail, so the test reports when one is fixed and the entry can go
KNOWN_FIRMWARE_BUGS: dict = {}

# what has to be on or at the machine for a case
GLASS = "glass on the platform"
NO_GLASS = "no glass on the platform"
# situations the test can't detect, declared in BARBOT_HARDWARE_SETUP
SETUPS = {
    "crusher_cover_open": "the crusher cover open",
    "board_starting": "the platform at the far end, and the board switched off and on once the test has connected",
}
NEEDS = {
    "crush_cover_open": [BoardType.CRUSHER, GLASS, "crusher_cover_open"],
    "draft_ingredient_empty": [GLASS],
    "draft_aborted": [GLASS],
    "draft_glas_removed": [NO_GLASS],
    "has_glas_true": [GLASS],
    "has_glas_false": [NO_GLASS],
    "mix_success": [BoardType.MIXER],
    "straw_success": [BoardType.STRAW],
}

# generated boundary cases (protocol/transcripts/boundaries.yaml): the refused
# ones only get a NAK, so they always run. Accepted ones would move, pump or
# change the settings the later cases rely on, so only these commands run them.
BOUNDARY_ACCEPTED_ON_HARDWARE = {"Delay"}

# lines sent (and finished) before a case, to start it from a known state
PREPARE = {
    # Move 500 must still run when ABORT arrives
    "move_aborted": ["Move 0"],
}

# answers whose number depends on the machine, not on the protocol
VARIABLE_GET_COMMANDS = {"GetWeight", "GetConnectedBoards"}

CASES = [case for case in load_cases() if not case.get("firmware", {}).get("legacy")]


def case_id(case: dict) -> str:
    return case["name"]


def is_heartbeat(line: str) -> bool:
    return line.split()[0] == "STATUS"


def answer_matches(expected: str, actual: str) -> bool:
    """Whether the board's line matches the transcript, allowing machine dependent numbers"""
    expected_parts, actual_parts = expected.split(), actual.split()
    if len(expected_parts) != len(actual_parts):
        return False
    variable = set()
    if expected_parts[0] == "ERROR":
        variable.add(3)
    elif expected_parts[0] == "ACK" and expected_parts[1] in VARIABLE_GET_COMMANDS:
        variable.add(2)
    for index, (want, got) in enumerate(zip(expected_parts, actual_parts)):
        if want != got and not (index in variable and re.fullmatch(r"-?\d+", got)):
            return False
    return True


class Board:
    """The connected mainboard and what the test knows about the machine"""

    def __init__(self, link: BoardLink):
        self.link = link
        self.connected_boards = 0

    def next_line(self, timeout: float, skip_heartbeats: bool = True) -> Optional[str]:
        """The next line from the board, None if nothing arrived in time"""
        deadline = time.monotonic() + timeout
        while True:
            line = self.link.read_line(max(0.0, deadline - time.monotonic()))
            if line is None or not (skip_heartbeats and is_heartbeat(line)):
                return line

    def command(self, line: str, timeout: float = 5) -> Optional[str]:
        """Send a line and return the board's answer to it.
        For the test's own setup only: answers to other commands (a late answer
        to an earlier try) are skipped, which the replay never does."""
        self.link.drain()
        self.link.send_line(line)
        name = line.split()[0]
        deadline = time.monotonic() + timeout
        while (answer := self.next_line(max(0.0, deadline - time.monotonic()))) is not None:
            if len(answer.split()) > 1 and answer.split()[1] == name:
                return answer
        return None

    def run_to_end(self, line: str):
        """Send a Do command and wait for its DONE or ERROR"""
        answer = self.command(line)
        assert answer == f"ACK {line.split()[0]}", f"{line}: {answer}"
        final = self.next_line(ANSWER_TIMEOUT_SEC)
        assert final and final.split()[0] in ("DONE", "ERROR"), f"{line}: {final}"

    def quiet_lines(self, seconds: float) -> list:
        """Every line except heartbeats that arrives within the given time"""
        deadline = time.monotonic() + seconds
        lines = []
        while (remaining := deadline - time.monotonic()) > 0:
            line = self.link.read_line(remaining)
            if line is not None and not is_heartbeat(line):
                lines.append(line)
        return lines

    def has_glass(self) -> bool:
        answer = self.command("HasGlas")
        assert answer in ("ACK HasGlas 0", "ACK HasGlas 1"), answer
        return answer.endswith("1")

    def wait_until_started(self):
        """Wait for the heartbeat, then until homing has finished and commands are answered"""
        assert self.next_line(HEARTBEAT_TIMEOUT_SEC, skip_heartbeats=False), "no heartbeat from the board"
        deadline = time.monotonic() + ANSWER_TIMEOUT_SEC
        while time.monotonic() < deadline:
            if self.command("IsIdle", timeout=1) == "ACK IsIdle 1":
                return
        pytest.fail("the board did not get idle")

    def apply_default_config(self):
        """Send the settings the Pi sends on connect, with the default values"""
        config = BarBotConfig(load_on_init=False)
        for line in (f"SetSpeed {config.max_speed}", f"SetAccel {config.max_accel}",
                     f"SetPumpPower {config.pump_power}",
                     f"SetBalanceCalibration {int(config.balance_calibration)}",
                     f"SetBalanceOffset {int(config.balance_offset)}"):
            assert self.command(line) == f"ACK {line.split()[0]}", line


@pytest.fixture(scope="module")
def board():
    link = open_board_link(HARDWARE)
    try:
        board = Board(link)
        board.wait_until_started()
        board.apply_default_config()
        answer = board.command("GetConnectedBoards")
        assert answer and answer.startswith("ACK GetConnectedBoards "), answer
        board.connected_boards = int(answer.split()[2])
        yield board
    finally:
        link.close()


def skip_unless_possible(case: dict, board: Board):
    name = case["name"]
    if name in NOT_ON_HARDWARE:
        pytest.skip(NOT_ON_HARDWARE[name])
    if case.get("boundary") == "accepted" and \
            sent_line(case["exchange"][0]).split()[0] not in BOUNDARY_ACCEPTED_ON_HARDWARE:
        pytest.skip("accepted boundary value: would move, pump or change the settings")
    for need in NEEDS.get(name, []):
        if isinstance(need, BoardType):
            if not board.connected_boards & (1 << need.value):
                pytest.skip(f"needs the {need.name.lower()} board")
        elif need in SETUPS:
            if need not in HARDWARE_SETUP:
                pytest.skip(f"needs {SETUPS[need]}, then BARBOT_HARDWARE_SETUP={need}")
        elif need in (GLASS, NO_GLASS) and board.has_glass() != (need == GLASS):
            pytest.skip(f"needs {need}")


def required_heartbeat(steps: list, index: int) -> bool:
    """A heartbeat step is waited for when a Pi line follows, or when the case is only heartbeats"""
    if index + 1 < len(steps) and sent_line(steps[index + 1]) is not None:
        return True
    return all("board" in step and is_heartbeat(str(step["board"])) for step in steps)


def replay(board: Board, case: dict):
    """Send the case's Pi lines and check the board's answers"""
    board.link.drain()
    steps = case["exchange"]
    for index, step in enumerate(steps):
        where = f"step {index} {step!r}"
        if "pi" in step:
            board.link.send_line(str(step["pi"]))
        elif "pi_raw" in step:
            board.link.send_raw(step["pi_raw"].encode("utf-8"))
        elif is_heartbeat(str(step["board"])):
            if required_heartbeat(steps, index):
                expected = str(step["board"])
                deadline = time.monotonic() + HEARTBEAT_TIMEOUT_SEC
                line = None
                while line != expected and time.monotonic() < deadline:
                    line = board.next_line(deadline - time.monotonic(), skip_heartbeats=False)
                    assert line is None or is_heartbeat(line), f"{where}: got {line!r}"
                assert line == expected, f"{where}: no heartbeat {expected!r}"
        else:
            expected = str(step["board"])
            line = board.next_line(ANSWER_TIMEOUT_SEC)
            assert line is not None, f"{where}: no answer"
            assert answer_matches(expected, line), f"{where}: got {line!r}"

    unexpected = board.quiet_lines(QUIET_SEC)
    assert not unexpected, f"lines after the end of the transcript: {unexpected}"


# Runs before the module's board fixture exists, so it gets the board while it
# is still homing: it connects, waits until the board is switched off, and
# reconnects as soon as it is back. Homing from the far end takes about 10 s,
# a Bluetooth connect about 3 s.
@pytest.mark.skipif("board_starting" not in HARDWARE_SETUP,
                    reason=f"needs {SETUPS['board_starting']}, then BARBOT_HARDWARE_SETUP=board_starting")
def test_commands_ignored_during_startup_on_hardware():
    case = next(case for case in CASES if case["name"] == "commands_ignored_during_startup")
    started = time.monotonic()
    deadline = started + STARTUP_CONNECT_TIMEOUT_SEC
    timeline = []

    def note(event: str):
        timeline.append(f"{time.monotonic() - started:6.1f} s  {event}")

    def connect() -> BoardLink:
        while True:
            note("connecting")
            try:
                link = open_board_link(HARDWARE)
                note("connected")
                return link
            except ConnectionError as error:
                note(f"connect failed: {error}")
                if time.monotonic() > deadline:
                    raise

    # wait for the power-off: the heartbeat stops
    link = connect()
    try:
        while link.read_line(HEARTBEAT_TIMEOUT_SEC) is not None:
            assert time.monotonic() < deadline, "the board was not switched off"
    except ConnectionError:
        pass
    finally:
        note("heartbeat stopped, board is off")
        link.close()

    link = connect()
    try:
        board = Board(link)
        try:
            replay(board, case)
        except AssertionError as error:
            note(f"replay failed: {str(error).splitlines()[0]}")
            timeline_text = "\n".join(timeline)
            if "ACK" in str(error):
                pytest.fail("the board answered, so homing had already finished when the link came up: "
                            f"move the platform to the far end (Move 800) and try again\n{timeline_text}")
            raise AssertionError(f"{error}\n{timeline_text}") from error
    finally:
        link.close()


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_transcript_on_hardware(case, board, request):
    skip_unless_possible(case, board)
    if case["name"] in KNOWN_FIRMWARE_BUGS:
        request.applymarker(pytest.mark.xfail(reason=KNOWN_FIRMWARE_BUGS[case["name"]], strict=True))
    for line in PREPARE.get(case["name"], []):
        board.run_to_end(line)
    replay(board, case)
