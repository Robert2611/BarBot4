"""Characterization tests: the mainboard firmware against the v4.6.0 transcripts (B-016).

Every case in protocol/transcripts/ is replayed against the real Protocol.cpp
and command table (ProtocolCommands.cpp), built natively with stubbed hardware
(`pio run -e native`, harness in replay.cpp). The firmware must answer with
exactly the recorded lines. These tests must keep passing unchanged when the
protocol code is refactored (B-017). Only change a transcript when the protocol
is changed on purpose.

How a transcript is played:
- `pi` lines are sent with "\\r\\n", `pi_raw` bytes one by one. They reach the
  firmware when the next answer is due, so a heartbeat recorded before the
  answer can still go out first (it was already on its way).
- `board: STATUS ...` means 300 ms passed without anything being sent.
- `board: DONE/ERROR ...` of a running Do command means the stubbed state
  machine reached the case's `firmware.outcome`. An abort (error 41) is only
  reported if ABORT actually reached the state machine.
- `firmware.value` becomes what the stubbed hardware reports for that command.
- Afterwards nothing else may have been sent.

Run from firmware/mainboard: python -m pytest host/replay
"""
import re
import subprocess
from pathlib import Path

import pytest
import yaml

MAINBOARD_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = MAINBOARD_DIR.parents[1]
TRANSCRIPTS_DIR = REPO_ROOT / "protocol" / "transcripts"
HARNESS = MAINBOARD_DIR / ".pio" / "build" / "native" / "program"

LINK_TIME_MS = 300  # PROTOCOL_LINK_TIME in Protocol.h
TIMEOUT_SEC = 10


def load_cases():
    """All cases of all transcript files, each with its file name added"""
    cases = []
    for path in sorted(TRANSCRIPTS_DIR.glob("*.yaml")):
        with open(path, encoding="utf-8") as file:
            for case in yaml.safe_load(file) or []:
                case["file"] = path.name
                cases.append(case)
    return cases


def define(name, header):
    """The integer value of a #define in a firmware header"""
    text = (MAINBOARD_DIR / header).read_text(encoding="utf-8")
    return int(re.search(rf"#define\s+{name}\s+(\d+)", text).group(1))


CASES = load_cases()
FIRMWARE_CASES = [case for case in CASES if not case.get("firmware", {}).get("legacy")]
GLASS_WEIGHT_MIN = define("GLASS_WEIGHT_MIN", "include/Configuration.h")


@pytest.fixture(scope="session")
def harness():
    """Build the native replay harness once per test run"""
    result = subprocess.run(["pio", "run", "-e", "native"], cwd=MAINBOARD_DIR,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    return HARNESS


class Firmware:
    """One run of the replay harness, i.e. a freshly started mainboard"""

    def __init__(self, harness: Path):
        self.process = subprocess.Popen([str(harness)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, bufsize=1)
        self.failures = []
        self.run(None)  # the heartbeat sent at startup

    def run(self, instruction):
        """Send one instruction, return the lines the firmware sent meanwhile"""
        if instruction is not None:
            self.process.stdin.write(instruction + "\n")
            self.process.stdin.flush()
        lines = []
        while True:
            reply = self.process.stdout.readline()
            if reply == "":
                raise RuntimeError(f"harness exited after {instruction!r}")
            reply = reply.rstrip("\n")
            if reply == "END":
                return lines
            if reply.startswith("OUT "):
                lines.append(reply[4:])
            elif reply.startswith("FAIL "):
                self.failures.append(reply[5:])
            else:
                raise RuntimeError(f"unexpected harness output {reply!r}")

    def close(self):
        self.process.stdin.close()
        self.process.wait(timeout=TIMEOUT_SEC)


def first_command(case):
    for step in case["exchange"]:
        if "pi" in step:
            return str(step["pi"]).split()[0]
        if "pi_raw" in step:
            return step["pi_raw"].split()[0]
    return None


def configure(firmware: Firmware, case):
    """Make the stubbed hardware behave as the case's `firmware` field says"""
    settings = case.get("firmware", {})
    if settings.get("started") is False:
        firmware.run("started 0")
    outcome = settings.get("outcome")
    if isinstance(outcome, dict):
        firmware.run(f"outcome error {outcome['error']} {outcome['param']}")
    if "value" in settings:
        value = settings["value"]
        command = first_command(case)
        if command == "GetWeight":
            firmware.run(f"weight {value}")
        elif command == "HasGlas":
            firmware.run(f"weight {GLASS_WEIGHT_MIN + 1 if value else 0}")
        elif command == "IsIdle":
            if not value:
                firmware.run("busy")
        elif command == "GetConnectedBoards":
            firmware.run(f"ping_result {value}")
        elif command == "GetFirmwareVersion":
            built = int(firmware.run("version")[0])
            if built != value:
                pytest.skip(f"needs a build that reports {value}, this one reports {built} "
                            "(firmware/shared/Version.h)")
        else:
            raise AssertionError(f"don't know how to make {command} report {value}")


def replay(firmware: Firmware, exchange):
    """Play an exchange against the firmware, return a list of mismatches"""
    sent = []      # lines the firmware sent that weren't compared yet
    pending = []   # (bytes, one_by_one) the Pi sent that the firmware hasn't read yet
    errors = []

    def deliver():
        for data, one_by_one in pending:
            chunks = [data[i:i + 1] for i in range(len(data))] if one_by_one else [data]
            for chunk in chunks:
                firmware.run(f"feed {chunk.hex()}")
                sent.extend(firmware.run("step 1"))
        pending.clear()

    for index, step in enumerate(exchange):
        if "pi" in step:
            pending.append(((str(step["pi"]) + "\r\n").encode(), False))
            continue
        if "pi_raw" in step:
            pending.append((step["pi_raw"].encode(), True))
            continue
        expected = str(step["board"])
        if not sent:
            if expected.startswith("STATUS "):
                sent.extend(firmware.run(f"step {LINK_TIME_MS + 1}"))
                deliver()
            else:
                deliver()
                if not sent and expected.split()[0] in ("DONE", "ERROR"):
                    firmware.run("finish")
                    sent.extend(firmware.run("step 1"))
        actual = sent.pop(0) if sent else None
        if actual != expected:
            errors.append(f"step {index}: expected {expected!r}, firmware sent {actual!r}")
            break
    else:
        deliver()
        if sent:
            errors.append(f"after the last step the firmware also sent {sent!r}")
    return errors + [f"harness: {failure}" for failure in firmware.failures]


@pytest.mark.parametrize("case", FIRMWARE_CASES, ids=lambda case: case["name"])
def test_firmware_answers_like_the_transcript(harness, case):
    firmware = Firmware(harness)
    try:
        configure(firmware, case)
        errors = replay(firmware, case["exchange"])
    finally:
        firmware.close()
    assert not errors, f"{case['file']}: {case['name']}\n" + "\n".join(errors)


def test_every_case_is_replayed():
    """Only legacy cases (older firmware) may be left out"""
    left_out = [case["name"] for case in CASES if case not in FIRMWARE_CASES]
    assert all(case.get("firmware", {}).get("legacy") for case in CASES if case["name"] in left_out)
    assert len(FIRMWARE_CASES) >= 60


# --- the replay itself must notice wrong answers ------------------------------

@pytest.mark.parametrize("exchange, problem", [
    ([{"pi": "SetSpeed 0"}, {"board": "ACK SetSpeed"}], "expected 'ACK SetSpeed'"),
    ([{"pi_raw": "SetSpeed 200.5\r\n"}, {"board": "ACK SetSpeed"}], "also sent"),
    ([{"pi": "IsIdle"}, {"board": "ACK IsIdle 1"}, {"board": "ACK IsIdle 1"}], "firmware sent None"),
    ([{"pi": "Draft 0 50"}, {"board": "ACK Draft"}, {"board": "STATUS IDLE"}], "'STATUS Draft'"),
    ([{"board": "DONE Draft"}], "no command is running"),
], ids=["wrong_answer", "unexpected_line", "missing_line", "wrong_heartbeat", "finish_while_idle"])
def test_replay_reports_mismatches(harness, exchange, problem):
    firmware = Firmware(harness)
    try:
        errors = replay(firmware, exchange)
    finally:
        firmware.close()
    assert any(problem in error for error in errors), errors


def test_abort_only_counts_when_it_reaches_the_state_machine(harness):
    exchange = [{"pi": "Draft 0 50"}, {"board": "ACK Draft"}, {"board": "ERROR Draft 41 30"}]
    firmware = Firmware(harness)
    try:
        firmware.run("outcome error 41 30")
        errors = replay(firmware, exchange)
    finally:
        firmware.close()
    assert any("ABORT never reached" in error for error in errors), errors
