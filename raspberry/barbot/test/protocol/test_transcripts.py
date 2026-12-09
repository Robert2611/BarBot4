"""Characterization tests: the Pi side of the protocol against the v4.6.0 transcripts.

These must keep passing unchanged when the protocol code is refactored
(B-017). Only change a transcript when the protocol is changed on purpose.
"""
import threading
from collections import defaultdict

import pytest

from barbot.barbottools import get_commands, get_errors
from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import ErrorType, FirmwareVersion
from barbot.logic.communication.connection.bluetooth import MainboardConnectionBluetooth

from .transcripts import (
    MAINBOARD_FIRMWARE_DIR, WAIT_TIMEOUT_SEC, Replay, ReplayConnection, ReplaySocket,
    load_cases, sent_line,
)

CASES = load_cases()
PYTHON_CASES = [case for case in CASES if "python" in case]
BYTE_LEVEL_CASES = [case for case in PYTHON_CASES if case["python"]["call"][0] != "connect"]


def case_id(case):
    return case["name"]


# --- the transcripts themselves ---------------------------------------------

def test_transcripts_are_found():
    assert len(CASES) > 50


def test_case_names_are_unique():
    names = [case["name"] for case in CASES]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("case", CASES, ids=case_id)
def test_case_is_well_formed(case):
    assert case.get("description"), "every case explains why it exists"
    assert case["exchange"], "every case has an exchange"
    for step in case["exchange"]:
        assert len(step) == 1 and next(iter(step)) in ("pi", "pi_raw", "pi_data", "board"), step
    if "python" in case:
        python = case["python"]
        assert python["call"][0] in ("do", "set", "get", "connect", "update_firmware")
        assert "pi_raw" not in str(case["exchange"]), "the Pi always sends whole lines"
        if "error" in python["result"]:
            assert python["result"]["error"] in ErrorType.__members__
        if "abort_at" in python:
            assert case["exchange"][python["abort_at"]] == {"pi": "ABORT"}


# Commands whose start can't fail in v4.6.0, so no NAK case exists for them:
# the Get commands always return a value, and Home only fails while another
# command runs, which is ignored without an answer instead.
CANNOT_FAIL = {"Home", "IsIdle", "GetWeight", "HasGlas", "GetFirmwareVersion", "GetFirmwareCommit"}


def _answers_by_command():
    """For each command name sent by the Pi: the kinds of answers a v4.6.0 board gave"""
    answers = defaultdict(set)
    for case in CASES:
        if case.get("firmware", {}).get("legacy"):
            continue
        command = None
        for step in case["exchange"]:
            line = sent_line(step)
            if line:
                command = line.split()[0] if line.split() else None
            elif "board" in step and command:
                kind, name = str(step["board"]).split()[:2]
                if name == command:
                    answers[command].add(kind)
    return answers


def test_every_firmware_command_has_a_success_and_a_failure_case():
    """Guards against a command being added to the firmware without a transcript"""
    answers = _answers_by_command()
    missing = []
    for command in get_commands(str(MAINBOARD_FIRMWARE_DIR)):
        name = command["name"]
        expected = {"ACK"} if name in CANNOT_FAIL else {"ACK", "NAK"}
        if command["type"] == "Do":
            expected.add("DONE")
        if not expected <= answers[name]:
            missing.append(f"{name}: has {sorted(answers[name])}, needs {sorted(expected)}")
    assert not missing, "\n".join(missing)


def test_commands_that_cannot_fail_have_no_failure_case():
    """If one of them gets a NAK case, it can fail after all and belongs off the list"""
    answers = _answers_by_command()
    assert not [name for name in CANNOT_FAIL if "NAK" in answers[name]]


def test_every_error_code_is_covered():
    used = set()
    for case in CASES:
        for step in case["exchange"]:
            parts = str(step.get("board", "")).split()
            if parts and parts[0] == "ERROR":
                used.add(int(parts[2]))
    assert used == set(get_errors(str(MAINBOARD_FIRMWARE_DIR)))


# --- replaying the Pi side ---------------------------------------------------

def run_call(mainboard: Mainboard, replay: Replay, python: dict):
    """Call the Mainboard method of the case, sending ABORT from a second thread if needed"""
    method, *args = python["call"]
    if method == "connect":
        return mainboard.connect("00:00:00:00:00:00")
    call = getattr(mainboard, method)
    if method == "update_firmware":
        # the image is written as text in the transcript
        args = [str(args[0]).encode("utf-8")]
    if "abort_at" not in python:
        return call(*args)
    outcome = {}
    worker = threading.Thread(target=lambda: outcome.update(result=call(*args)), daemon=True)
    worker.start()
    assert replay.wait_until_reader_waits_at(python["abort_at"]), "Pi never got to the abort"
    mainboard.send_abort()
    worker.join(WAIT_TIMEOUT_SEC * 2)
    assert not worker.is_alive(), "the Do command did not finish after ABORT"
    return outcome["result"]


def check_result(case: dict, mainboard: Mainboard, replay: Replay, result):
    python = case["python"]
    assert not replay.errors, "\n".join(replay.errors)
    assert replay.finished, f"transcript not finished, stopped at step {replay.position}"
    expected = python["result"]
    if python["call"][0] == "connect":
        assert result is expected["connected"]
        version = FirmwareVersion(*(int(p) for p in python["firmware_version"][1:].split(".")))
        assert mainboard.firmware_version == version
        if "firmware_commit" in python:
            assert mainboard.firmware_commit == python["firmware_commit"]
    else:
        assert result.error == ErrorType[expected["error"]]
        assert result.return_parameters == expected["return_parameters"]


@pytest.mark.parametrize("case", PYTHON_CASES, ids=case_id)
def test_mainboard_line_level(case):
    replay = Replay(case["exchange"])
    mainboard = Mainboard(ReplayConnection(replay))
    result = run_call(mainboard, replay, case["python"])
    check_result(case, mainboard, replay, result)


def bluetooth_mainboard(replay: Replay) -> Mainboard:
    connection = MainboardConnectionBluetooth()
    connection._conn = ReplaySocket(replay)
    connection._is_connected = True
    return Mainboard(connection)


@pytest.mark.parametrize("case", BYTE_LEVEL_CASES, ids=case_id)
def test_bluetooth_byte_level(case):
    replay = Replay(case["exchange"])
    mainboard = bluetooth_mainboard(replay)
    result = run_call(mainboard, replay, case["python"])
    check_result(case, mainboard, replay, result)


# --- known bugs, these turn into passes when fixed ---------------------------

class CoalescingSocket(ReplaySocket):
    """Delivers the ACK and the next board line in one chunk, as Bluetooth may do"""

    def recv(self, size: int) -> bytes:
        first = super().recv(size)
        if first.startswith(b"ACK") and not self.replay.finished and "board" in self.replay.steps[self.replay.position]:
            return first + super().recv(size)
        return first


def test_bluetooth_keeps_every_line_of_a_chunk():
    exchange = [{"pi": "Draft 0 50"}, {"board": "ACK Draft"}, {"board": "DONE Draft"}]
    replay = Replay(exchange)
    connection = MainboardConnectionBluetooth()
    connection._conn = CoalescingSocket(replay)
    connection._is_connected = True
    result = Mainboard(connection).do("Draft", 0, 50)
    assert result.error == ErrorType.NONE
    assert not replay.errors, "\n".join(replay.errors)
