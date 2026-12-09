"""Connecting while the mainboard is still homing (B-043).

Until homing has finished the board sends heartbeats but ignores every command
(transcript commands_ignored_during_startup). Before, the Pi then took it for
legacy firmware (v0.0.0) and sent its settings into the void.
"""
import logging

import pytest

from barbot.logic.communication import Command, Mainboard
from barbot.logic.communication.connection.mockup import InstantClock, MainboardConnectionMockup
from barbot.logic.communication.mainboard import MAX_RETRIES
from barbot.logic.config import BarBotConfig, PortConfiguration
from barbot.logic.core import BarBotContext
from barbot.logic.core import states
from barbot.logic.core.states import IdleState, StartupState

V4_7_0 = 40700
IGNORED = ("STATUS IDLE", "STATUS IDLE")
SETTINGS = [Command.SET_LED, Command.SET_SPEED, Command.SET_ACCEL, Command.SET_PUMP_POWER,
            Command.SET_BALANCE_CALIBRATION, Command.SET_BALANCE_OFFSET]


@pytest.fixture(name="fake")
def fixture_fake(monkeypatch):
    monkeypatch.setattr(states.time, "sleep", lambda _seconds: None)
    fake = MainboardConnectionMockup(clock=InstantClock())
    fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, V4_7_0)
    return fake


def homing_for(fake, ignored_tries: int):
    """The board ignores this many GetFirmwareVersion before it has homed"""
    for _ in range(ignored_tries):
        fake.script(Command.GET_FIRMWARE_VERSION, *IGNORED)


def start_up(fake, board):
    config = BarBotConfig(load_on_init=False)
    config.stirrer_connected = False
    state = StartupState(config, PortConfiguration(load_on_init=False), board, BarBotContext())
    for update in range(20):
        next_state = state.update()
        if next_state is not None:
            return next_state, update + 1
    raise AssertionError("StartupState never finished")


def sent_commands(fake):
    return [line.split()[0] for line in fake.sent_lines]


def test_connect_during_homing_does_not_know_the_version_yet(fake, caplog):
    homing_for(fake, MAX_RETRIES)
    board = Mainboard(fake)
    with caplog.at_level(logging.INFO):
        assert board.connect("00:00:00:00:00:00")
    assert str(board.firmware_version) == "v0.0.0"
    assert not board.firmware_version_answered
    assert "homing" in caplog.text and "legacy" not in caplog.text


@pytest.mark.parametrize("ignored_startup_tries", [1, 2])
def test_startup_reads_the_version_once_homing_has_finished(fake, ignored_startup_tries):
    homing_for(fake, MAX_RETRIES * (1 + ignored_startup_tries))
    board = Mainboard(fake)
    board.connect("00:00:00:00:00:00")

    next_state, updates = start_up(fake, board)

    assert next_state is IdleState
    assert updates == ignored_startup_tries + 1
    assert str(board.firmware_version) == "v4.7.0"
    assert board.firmware_version_answered
    assert board.supports_update_firmware_command
    # the settings are sent only after the board answered, so none is ignored
    commands = sent_commands(fake)
    last_version = max(i for i, command in enumerate(commands)
                       if command == Command.GET_FIRMWARE_VERSION)
    assert commands[last_version + 1:] == [Command.GET_CONNECTED_BOARDS, *SETTINGS]
    assert commands.count(Command.GET_FIRMWARE_VERSION) == \
        MAX_RETRIES * (1 + ignored_startup_tries) + 1


def test_startup_does_not_ask_again_when_connect_read_the_version(fake):
    board = Mainboard(fake)
    board.connect("00:00:00:00:00:00")
    fake.sent_lines.clear()

    next_state, updates = start_up(fake, board)

    assert (next_state, updates) == (IdleState, 1)
    assert sent_commands(fake) == [Command.GET_CONNECTED_BOARDS, *SETTINGS]


def test_legacy_firmware_answers_nak_and_starts_up_at_once(fake, caplog):
    for _ in range(MAX_RETRIES):
        fake.script(Command.GET_FIRMWARE_VERSION, f"NAK {Command.GET_FIRMWARE_VERSION}")
    board = Mainboard(fake)
    with caplog.at_level(logging.INFO):
        board.connect("00:00:00:00:00:00")
    assert board.firmware_version_answered
    assert str(board.firmware_version) == "v0.0.0"
    assert "legacy" in caplog.text
    fake.sent_lines.clear()

    assert start_up(fake, board) == (IdleState, 1)
    assert Command.GET_FIRMWARE_VERSION not in sent_commands(fake)
    assert not board.supports_update_firmware_command

