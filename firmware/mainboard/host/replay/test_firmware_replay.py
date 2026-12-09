"""Characterization tests: the mainboard firmware against the v4.6.0 transcripts (B-016).

Every case in protocol/transcripts/ is replayed against the real Protocol.cpp
and command table (ProtocolCommands.cpp), built natively with stubbed hardware
(`pio run -e native`, harness in replay.cpp). The firmware must answer with
exactly the recorded lines. These tests must keep passing unchanged when the
protocol code is refactored (B-017). Only change a transcript when the protocol
is changed on purpose.

How a transcript is played:
- `pi` lines are sent with "\\r\\n", `pi_raw` bytes one by one, `pi_data`
  (UpdateFirmware's image) as one block. They reach the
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
import queue
import re
import subprocess
import threading
from pathlib import Path

import pytest
import yaml

MAINBOARD_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = MAINBOARD_DIR.parents[1]
TRANSCRIPTS_DIR = REPO_ROOT / "protocol" / "transcripts"
# the harness builds: placeholder version (shared/Version.h) and stamped v4.7.0
HARNESS_ENVS = ["native", "native_stamped"]

LINK_TIME_MS = 300  # PROTOCOL_LINK_TIME in Protocol.h
# how long one harness instruction may take before the case fails (a firmware
# loop that never ends must fail the test, not hang CI)
TIMEOUT_SEC = 10
# legacy cases describe firmware older than v4.6.0 and are only replayed on the Pi side
LEFT_OUT = {"connect_legacy_firmware", "connect_release_v4_6_0"}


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


def placeholder_version():
    """GetFirmwareVersion of a development build: the placeholder in shared/Version.h, encoded"""
    text = (MAINBOARD_DIR.parent / "shared" / "Version.h").read_text(encoding="utf-8")
    major, minor, patch = re.search(r'"v(\d+)\.(\d+)\.(\d+)"', text).groups()
    return int(major) * 10000 + int(minor) * 100 + int(patch)


PLACEHOLDER_VERSION = placeholder_version()


@pytest.fixture(scope="session")
def harnesses():
    """Build the native replay harnesses once per test run: {firmware version value: path}"""
    builds = {}
    for env in HARNESS_ENVS:
        result = subprocess.run(["pio", "run", "-e", env], cwd=MAINBOARD_DIR,
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stdout + result.stderr
        path = MAINBOARD_DIR / ".pio" / "build" / env / "program"
        firmware = Firmware(path)
        try:
            version = int(firmware.run("version")[0])
        finally:
            firmware.close()
        builds[version] = path
    assert len(builds) == len(HARNESS_ENVS), f"the builds report the same version: {builds}"
    return builds


@pytest.fixture(scope="session")
def harness(harnesses):
    """The harness with the placeholder version, i.e. a normal development build"""
    return harnesses[PLACEHOLDER_VERSION]


class Firmware:
    """One run of the replay harness, i.e. a freshly started mainboard"""

    def __init__(self, harness: Path):
        self.process = subprocess.Popen([str(harness)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, bufsize=1)
        self.failures = []
        self.transcript = []  # everything the harness printed, for error messages
        # read in a thread, so a harness that stops answering can't block the test
        self._replies = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.run(None)  # the heartbeat sent at startup

    def _read(self):
        for reply in self.process.stdout:
            self._replies.put(reply.rstrip("\n"))
        self._replies.put(None)  # the harness exited

    def run(self, instruction):
        """Send one instruction, return the lines the firmware sent meanwhile"""
        if instruction is not None:
            self.process.stdin.write(instruction + "\n")
            self.process.stdin.flush()
        lines = []
        while True:
            try:
                reply = self._replies.get(timeout=TIMEOUT_SEC)
            except queue.Empty:
                self.process.kill()
                raise AssertionError(f"harness didn't finish {instruction!r} within {TIMEOUT_SEC} s "
                                     f"(endless loop in the firmware?), output so far: {self.transcript}")
            if reply is None:
                raise AssertionError(f"harness exited during {instruction!r}, output so far: {self.transcript}")
            self.transcript.append(reply)
            if reply == "END":
                return lines
            if reply.startswith("OUT "):
                lines.append(reply[4:])
            elif reply.startswith("FAIL "):
                self.failures.append(reply[5:])
            else:
                raise AssertionError(f"unexpected harness output {reply!r}")

    def close(self):
        if self.process.poll() is None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=TIMEOUT_SEC)
            except subprocess.TimeoutExpired:
                self.process.kill()


def first_command(case):
    """Name of the first command the Pi sends, None if it sends none"""
    for step in case["exchange"]:
        line = str(step["pi"]) if "pi" in step else step.get("pi_raw")
        if line is not None and line.split():
            return line.split()[0]
    return None


def configure(firmware: Firmware, case):
    """Make the stubbed hardware behave as the case's `firmware` field says"""
    settings = case.get("firmware", {})
    if settings.get("started") is False:
        firmware.run("started 0")
    if settings.get("update_begin_fails"):
        firmware.run("update_begin_fails")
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
        elif command in ("GetFirmwareVersion", "GetFirmwareCommit"):
            pass  # chosen by building the harness with that version or commit, see harness_for()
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
        if "pi_data" in step:
            pending.append((str(step["pi_data"]).encode(), False))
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


def harness_for(case, harnesses):
    """The build that reports the version a GetFirmwareVersion case expects, or
    the commit a GetFirmwareCommit case expects, else the normal one"""
    value = case.get("firmware", {}).get("value")
    if first_command(case) == "GetFirmwareVersion":
        assert value in harnesses, (f"no harness build reports {value}, add a native env with that "
                                    f"FIRMWARE_VERSION (builds: {harnesses})")
        return harnesses[value]
    if first_command(case) == "GetFirmwareCommit":
        by_commit = {commit_of(path): path for path in harnesses.values()}
        assert value in by_commit, (f"no harness build reports the commit {value}, add a native env with that "
                                    f"FIRMWARE_COMMIT (builds: {by_commit})")
        return by_commit[value]
    return harnesses[PLACEHOLDER_VERSION]


def commit_of(harness: Path) -> int:
    """The GetFirmwareCommit value a harness build reports"""
    firmware = Firmware(harness)
    try:
        return int(firmware.run("commit")[0])
    finally:
        firmware.close()


@pytest.mark.parametrize("case", FIRMWARE_CASES, ids=lambda case: case["name"])
def test_firmware_answers_like_the_transcript(harnesses, case):
    firmware = Firmware(harness_for(case, harnesses))
    try:
        configure(firmware, case)
        errors = replay(firmware, case["exchange"])
    finally:
        firmware.close()
    assert not errors, f"{case['file']}: {case['name']}\n" + "\n".join(errors)


def test_every_case_is_replayed():
    """Only the cases listed in LEFT_OUT may be left out, so a wider filter can't drop cases silently"""
    left_out = {case["name"] for case in CASES} - {case["name"] for case in FIRMWARE_CASES}
    assert left_out == LEFT_OUT
    assert len(CASES) == len({case["name"] for case in CASES}), "case names must be unique"


def test_both_versions_are_built(harnesses):
    """The placeholder build reports v99.99.99, the stamped one v4.7.0"""
    assert PLACEHOLDER_VERSION == 999999
    assert sorted(harnesses) == [40700, PLACEHOLDER_VERSION]


def test_only_the_stamped_build_has_a_commit(harnesses):
    """A local build has no FIRMWARE_COMMIT (0); the stamped one its first 7 hex digits, 1a2b3c4"""
    assert commit_of(harnesses[PLACEHOLDER_VERSION]) == 0
    assert commit_of(harnesses[40700]) == 0x1a2b3c4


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


def spec_value(name):
    """A firmware_update value of protocol/protocol.yaml"""
    with open(REPO_ROOT / "protocol" / "protocol.yaml", encoding="utf-8") as file:
        return yaml.safe_load(file)["firmware_update"][name]


def test_update_firmware_writes_an_image_of_several_chunks(harness):
    """Every chunk is acknowledged with the bytes so far, the board writes exactly
    the bytes sent (the \\n after the command's \\r is not part of the image), and
    it restarts after DONE"""
    chunk = spec_value("chunk_size")
    image = bytes(range(256)) * ((2 * chunk + 100) // 256 + 1)
    image = b"\n" + image[: 2 * chunk + 99]  # an image may start with \n itself
    exchange = [{"pi": f"UpdateFirmware {len(image)}"}, {"board": "ACK UpdateFirmware"}]
    for start in range(0, len(image), chunk):
        part = image[start:start + chunk]
        exchange.append({"pi_data": part.decode("latin-1")})
        exchange.append({"board": f"ACK UpdateFirmware {start + len(part)}"})
    exchange.append({"board": "DONE UpdateFirmware"})

    firmware = Firmware(harness)
    try:
        # pi_data is encoded as UTF-8 by replay(), so feed the bytes directly here
        sent = []
        sent += firmware.run(f"feed {(exchange[0]['pi'] + chr(13) + chr(10)).encode().hex()}")
        sent += firmware.run("step 1")
        for start in range(0, len(image), chunk):
            firmware.run(f"feed {image[start:start + chunk].hex()}")
            sent += firmware.run("step 1")
        written = bytes.fromhex(firmware.run("written")[0])
        restarting = firmware.run("restarting")[0]
    finally:
        firmware.close()
    expected = [step["board"] for step in exchange if "board" in step]
    assert sent == expected
    assert firmware.failures == []
    assert written == image
    assert restarting == "1"


def test_update_firmware_drops_what_still_arrives_after_an_error(harness):
    """After the image check failed, the rest of a chunk the Pi was still sending
    is not read as command lines"""
    firmware = Firmware(harness)
    try:
        firmware.run("outcome error 44 9")
        sent = firmware.run(f"feed {'UpdateFirmware 3'.encode().hex()}0d0a")
        sent += firmware.run("step 1")
        sent += firmware.run(f"feed {b'abc'.hex()}")
        sent += firmware.run("step 1")
        # bytes that look like a command, still arriving right after the ERROR
        sent += firmware.run(f"feed {b'Move 100' .hex()}0d")
        sent += firmware.run("step 1")
        restarting = firmware.run("restarting")[0]
    finally:
        firmware.close()
    assert sent == ["ACK UpdateFirmware", "ACK UpdateFirmware 3", "ERROR UpdateFirmware 44 9"]
    assert restarting == "0"
