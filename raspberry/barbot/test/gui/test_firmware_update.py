"""Firmware update from the admin Updates screen (B-038): which versions it shows,
when it offers the update, the confirmation, and how the update ends."""
import json
import threading

import pytest
from PyQt5 import QtWidgets

from barbot.firmware import FIRMWARE_ENV, BundledFirmware
from barbot.gui.view.admin import AdminLogin, Updates
from barbot.gui.view.general import BusyView
from barbot.logic.communication import Command
from barbot.logic.communication.protocol_spec import FIRMWARE_UPDATE_CHUNK_SIZE
from barbot.logic.core.common import BarBotStateEnum, UserMessageType, UserNoticeType

from .machine import Machine, use_temporary_data

IMAGE = bytes(range(256)) * 20


@pytest.fixture(name="folders")
def fixture_folders(monkeypatch, tmp_path):
    return use_temporary_data(monkeypatch, tmp_path)


@pytest.fixture(name="bundle")
def fixture_bundle(monkeypatch, tmp_path):
    """Put a firmware next to the app; bundle(version) with None for a dev build"""
    path = tmp_path / "mainboard_ota.bin"

    def bundle(version="v4.8.0", commit=None):
        path.write_bytes(IMAGE)
        if version is not None:
            info = {"firmware_version": version}
            if commit is not None:
                info["commit"] = commit
            path.with_suffix(".json").write_text(json.dumps(info))
        monkeypatch.setenv(FIRMWARE_ENV, str(path))
        return path
    return bundle


@pytest.fixture(name="machine_factory")
def fixture_machine_factory(qtbot, folders):
    machines = []

    def factory(board_version=40700, board_commit=0):
        machine = Machine(qtbot)
        machine.fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, board_version)
        machine.fake.set_result_for_getter(Command.GET_FIRMWARE_COMMIT, board_commit)
        machines.append(machine)
        machine.start()
        return machine
    yield factory
    for machine in machines:
        machine.stop()


def open_updates(machine):
    machine.open_admin()
    assert isinstance(machine.view, AdminLogin)
    for digit in "0000":
        machine.tap(digit)
    machine.tap("Enter")
    machine.tap("Updates")
    assert isinstance(machine.view, Updates)


def labels(machine):
    return [label.text() for label in machine.view.findChildren(QtWidgets.QLabel)
            if label.isVisibleTo(machine.view)]


# --- the Updates screen -----------------------------------------------------------

def test_the_update_from_the_system_screen(machine_factory, bundle):
    bundle("v4.8.0")
    machine = machine_factory(40700)
    machine.fake.firmware_version_after_update = 40800
    open_updates(machine)
    assert "Mainboard: v4.7.0" in labels(machine)
    assert "Mitgeliefert: v4.8.0" in labels(machine)

    machine.tap("Firmware aktualisieren")
    question = "\n".join(labels(machine))
    assert "Von v4.7.0 auf v4.8.0" in question
    assert "Plattform fährt zum Start" in question
    # a real update takes a while: hold the board's restart until the busy screen is
    # up, as on the machine; without, the fake could finish before the screen changed
    restarted = threading.Event()
    connect = machine.fake.connect

    def connect_after_the_restart(*args, **kwargs):
        restarted.wait(10)
        return connect(*args, **kwargs)
    machine.fake.connect = connect_after_the_restart
    machine.tap("Aktualisieren")
    machine.wait_until(lambda: isinstance(machine.view, BusyView))
    restarted.set()

    # it worked: a note on top, nothing to confirm, and back on the Updates screen
    machine.wait_splash("Firmware v4.8.0 installiert")
    machine.wait_idle()
    assert UserMessageType.FIRMWARE_UPDATE_FAILED not in [screen[0] for screen in machine.screens]
    assert machine.fake.updated_image == IMAGE
    assert machine.sent(Command.UPDATE_FIRMWARE) == [f"UpdateFirmware {len(IMAGE)}"]
    # the board restarted: the settings are sent again
    assert machine.sent("SetSpeed")
    machine.wait_until(lambda: isinstance(machine.view, Updates))
    # the screen shows the board's new version and offers no update to it
    machine.wait_until(lambda: "Mainboard: v4.8.0" in labels(machine))
    assert "Die Firmware ist aktuell." in labels(machine)
    assert not machine.buttons("Firmware aktualisieren")


def test_the_screen_says_the_board_restarts(machine_factory, bundle):
    """Once the image is sent the bar is full, but the board still checks it,
    restarts and homes: the screen says so instead of a full bar"""
    bundle("v4.8.0")
    machine = machine_factory(40700)
    machine.fake.firmware_version_after_update = 40800
    restarted = threading.Event()
    connect = machine.fake.connect

    def connect_after_the_restart(*args, **kwargs):
        restarted.wait(10)
        return connect(*args, **kwargs)
    machine.fake.connect = connect_after_the_restart
    machine.bot.start_firmware_update(machine.bot.firmware_update_offer())
    machine.wait_until(lambda: "Mainboard startet neu" in labels(machine))
    assert any("Die Plattform fährt zum Start, bitte warten." in text for text in labels(machine))
    assert not [bar for bar in machine.view.findChildren(QtWidgets.QProgressBar) if bar.isVisibleTo(machine.view)]
    restarted.set()
    machine.wait_splash("Firmware v4.8.0 installiert")
    machine.wait_idle()


def test_the_confirmation_can_be_cancelled(machine_factory, bundle):
    bundle("v4.8.0")
    machine = machine_factory(40700)
    open_updates(machine)
    machine.tap("Firmware aktualisieren")
    machine.tap("Abbrechen")
    assert machine.buttons("Firmware aktualisieren")
    assert machine.bot.state == BarBotStateEnum.IDLE
    assert machine.sent(Command.UPDATE_FIRMWARE) == []


def test_the_progress_is_shown(machine_factory, bundle, qtbot):
    bundle("v4.8.0")
    machine = machine_factory(40700)
    machine.fake.script(Command.UPDATE_FIRMWARE, "ACK UpdateFirmware", f"ACK UpdateFirmware {FIRMWARE_UPDATE_CHUNK_SIZE}",
                        "ERROR UpdateFirmware 43 448")
    machine.bot.start_firmware_update(machine.bot.firmware_update_offer())
    machine.wait_screen(UserMessageType.FIRMWARE_UPDATE_FAILED)
    bars = machine.view.findChildren(QtWidgets.QProgressBar)
    assert len(bars) == 1
    assert bars[0].value() == FIRMWARE_UPDATE_CHUNK_SIZE * 100 // len(IMAGE)
    assert machine.view._title_label.text() == "Firmware wird übertragen"  # pylint: disable=protected-access
    machine.tap("OK")
    machine.wait_idle()


@pytest.mark.parametrize("bundled, board_version, expected", [
    ("v4.8.0", 40800, "Die Firmware ist aktuell."),
    ("v4.8.0", 40600, "Diese Firmware kann nur per USB aktualisiert werden."),
    (False, 40700, "Mitgeliefert: keine"),
])
def test_no_update_offered(machine_factory, bundle, bundled, board_version, expected):
    if bundled:
        bundle(bundled)
    machine = machine_factory(board_version)
    open_updates(machine)
    assert expected in labels(machine)
    assert not machine.buttons("Firmware aktualisieren")


@pytest.mark.parametrize("bundled, board_version", [
    ("v4.6.9", 40700),       # going back
    (None, 40800),           # a dev build next to the app
    ("v99.99.99", 999999),   # both dev builds: which one isn't known
])
def test_update_offered(machine_factory, bundle, bundled, board_version):
    bundle(bundled)
    machine = machine_factory(board_version)
    open_updates(machine)
    if bundled is None:
        assert "Mitgeliefert: Entwicklungsstand" in labels(machine)
    assert machine.buttons("Firmware aktualisieren")


# --- development builds, told apart by their commit (B-042) --------------------------

COMMIT = "1a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d"


def test_the_same_development_build_is_not_offered_again(machine_factory, bundle):
    bundle("v99.99.99", COMMIT)
    machine = machine_factory(999999, 0x1a2b3c4)
    open_updates(machine)
    assert "Mainboard: v99.99.99 (1a2b3c4)" in labels(machine)
    assert "Mitgeliefert: v99.99.99 (1a2b3c4)" in labels(machine)
    assert "Die Firmware ist aktuell." in labels(machine)
    assert not machine.buttons("Firmware aktualisieren")


@pytest.mark.parametrize("bundled_commit, board_commit", [
    (COMMIT, 0x7654321),   # another development build
    (COMMIT, 0),           # the board's build has no commit (or is v4.6.0)
    (None, 0x1a2b3c4),     # the bundled build has none
], ids=["other build", "board unknown", "bundle unknown"])
def test_another_or_an_unknown_development_build_is_offered(machine_factory, bundle, bundled_commit, board_commit):
    bundle("v99.99.99", bundled_commit)
    machine = machine_factory(999999, board_commit)
    open_updates(machine)
    assert machine.buttons("Firmware aktualisieren")


def test_the_confirmation_shows_both_commits(machine_factory, bundle):
    bundle("v99.99.99", COMMIT)
    machine = machine_factory(999999, 0x7654321)
    open_updates(machine)
    machine.tap("Firmware aktualisieren")
    text = "\n".join(labels(machine))
    assert "Von v99.99.99 (7654321) auf v99.99.99 (1a2b3c4)." in text


def test_a_release_is_not_asked_for_its_commit(machine_factory, bundle):
    bundle("v4.8.0", COMMIT)
    machine = machine_factory(40700, 0x1a2b3c4)
    assert not machine.sent(Command.GET_FIRMWARE_COMMIT)
    open_updates(machine)
    assert "Mainboard: v4.7.0" in labels(machine)


# --- how the update ends -----------------------------------------------------------

def run_update(machine, firmware):
    machine.bot.start_firmware_update(firmware)
    notices = []
    show_notice = machine.bot.on_notice

    def record(notice):
        notices.append(notice)
        show_notice(notice)
    machine.bot.on_notice = record
    machine.wait_until(lambda: notices or machine.bot.current_message == UserMessageType.FIRMWARE_UPDATE_FAILED)
    return notices[0] if notices else machine.bot.current_message


def test_the_old_version_after_the_restart_failed(machine_factory, bundle):
    path = bundle("v4.8.0")
    machine = machine_factory(40700)
    # the board went back to its old firmware
    assert run_update(machine, BundledFirmware(path, "v4.8.0")) == UserMessageType.FIRMWARE_UPDATE_FAILED
    machine.wait_screen(UserMessageType.FIRMWARE_UPDATE_FAILED)
    machine.tap("OK")
    machine.wait_idle()


def test_a_dev_build_counts_as_installed_whatever_it_reports(machine_factory, bundle):
    path = bundle(None)
    machine = machine_factory(40700)
    machine.fake.firmware_version_after_update = 999999
    assert run_update(machine, BundledFirmware(path)) == UserNoticeType.FIRMWARE_UPDATE_DONE


def test_an_unreadable_image_is_not_sent(machine_factory, tmp_path):
    machine = machine_factory(40700)
    missing = BundledFirmware(tmp_path / "missing.bin", "v4.8.0")
    assert run_update(machine, missing) == UserMessageType.FIRMWARE_UPDATE_FAILED
    assert machine.sent(Command.UPDATE_FIRMWARE) == []


def test_a_board_that_does_not_come_back(machine_factory, bundle):
    path = bundle("v4.8.0")
    machine = machine_factory(40700)
    machine.fake.connect = lambda identifier="": False
    assert run_update(machine, BundledFirmware(path, "v4.8.0")) == UserMessageType.FIRMWARE_UPDATE_FAILED
    machine.wait_screen(UserMessageType.FIRMWARE_UPDATE_FAILED)
    machine.tap("OK")
    machine.wait_until(lambda: machine.bot.state == BarBotStateEnum.CONNECTING)


def test_a_board_that_answers_only_after_homing(machine_factory, bundle):
    path = bundle("v4.8.0")
    machine = machine_factory(40700)
    machine.fake.firmware_version_after_update = 40800
    # first connect while homing: GetFirmwareVersion is ignored (3 tries), then once more
    ignored = ("STATUS IDLE", "STATUS IDLE")
    for _ in range(4):
        machine.fake.script(Command.GET_FIRMWARE_VERSION, *ignored)
    assert run_update(machine, BundledFirmware(path, "v4.8.0")) == UserNoticeType.FIRMWARE_UPDATE_DONE


def test_no_update_while_busy(machine_factory, bundle):
    path = bundle("v4.8.0")
    machine = machine_factory(40700)
    machine.bot._is_transitioning = True
    machine.bot.start_firmware_update(BundledFirmware(path, "v4.8.0"))
    machine.bot._is_transitioning = False
    assert machine.bot._next_state_by_class is None
    assert machine.bot.state == BarBotStateEnum.IDLE
