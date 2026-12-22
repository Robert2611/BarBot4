"""The admin menu sorted by the party evening (B-060): the home with its status strip and
groups, Flaschen, Pumpen füllen, Module, Reinigen, System and shutting down"""
# pylint: disable=missing-function-docstring
import pytest
import yaml

from barbot.gui.view.admin import (
    BalanceCalibration, Bottles, Cleaning, Modules, Overview, Priming, RecipeSets, System,
)
from barbot.gui.view.admin import overview, priming, system
from barbot.gui.view.admin.boards import BoardState
from barbot.logic.communication import BoardType
from barbot.logic.config import get_ingredient_by_identifier
from barbot.logic.core.common import UserMessageType
from barbot.logic.communication.connection.mockup import HOLD
from barbot.logic.core.states import PRIMING_ML

from .machine import GIN, Machine, use_temporary_data
from .test_dialogs import error
from .test_firmware_update import labels

VODKA = get_ingredient_by_identifier("vodka")
SIRUP = get_ingredient_by_identifier("sirup grenadine")


@pytest.fixture(name="folders")
def fixture_folders(monkeypatch, tmp_path):
    return use_temporary_data(monkeypatch, tmp_path)


FLAGS = {BoardType.CRUSHER: "ice_crusher_connected", BoardType.STRAW: "straw_dispenser_connected"}


def make_machine(qtbot, boards=None, missing=(), off=()):
    """A machine on the fake mainboard; boards in `missing` are turned on only after it
    started, so the start doesn't stop to say they are missing, boards in `off` are off"""
    machine = Machine(qtbot, boards=boards)
    for board in list(missing) + list(off):
        setattr(machine.config, FLAGS[board], False)
    machine.start()
    for board in missing:
        setattr(machine.config, FLAGS[board], True)
    return machine


@pytest.fixture(name="machine")
def fixture_machine(qtbot, folders):  # pylint: disable=unused-argument
    machine = make_machine(qtbot)
    yield machine
    machine.stop()


def log_in(machine):
    machine.open_admin()
    for digit in "0000":
        machine.tap(digit)
    machine.tap("Enter")
    assert isinstance(machine.view, Overview)


# --- the home ---------------------------------------------------------------------

def test_the_home_says_what_is_behind_each_entry(machine):
    log_in(machine)
    view = machine.view
    assert view.subtitle("1 Rezeptset") == "Aktiv: Standard"
    assert view.subtitle("2 Flaschen") == "1 von 12 belegt"
    assert view.subtitle("3 Pumpen füllen") == f"{PRIMING_ML} ml je Pumpe"
    assert view.subtitle("Updates").startswith("Version ")
    for title, page in [("1 Rezeptset", RecipeSets), ("2 Flaschen", Bottles), ("3 Pumpen füllen", Priming),
                        ("4 Reinigen", Cleaning), ("Module", Modules), ("System", System)]:
        machine.tap(title)
        assert isinstance(machine.view, page)
        machine.tap("‹ Admin")


def test_updates_says_when_there_is_new_firmware(machine, monkeypatch):
    monkeypatch.setattr(machine.bot, "firmware_update_offer", lambda: object())
    log_in(machine)
    assert machine.view.subtitle("Updates") == "Neue Firmware"


@pytest.mark.parametrize("version, short", [(None, "?"), ("4.8.0", "4.8.0"), ("4.8.1.dev3+g12ab", "4.8.1")])
def test_short_version(version, short):
    assert overview.short_version(version) == short


def test_the_status_strip_shows_missing_and_unused_boards(qtbot, folders):  # pylint: disable=unused-argument
    machine = make_machine(qtbot, boards=[BoardType.BALANCE, BoardType.MIXER, BoardType.SUGAR],
                           missing=[BoardType.CRUSHER], off=[BoardType.STRAW])
    try:
        log_in(machine)
        states = machine.view.board_states
        assert states[BoardType.BALANCE] == BoardState.READY
        assert states[BoardType.CRUSHER] == BoardState.MISSING
        assert states[BoardType.STRAW] == BoardState.UNUSED
        assert "Fehlt" in labels(machine)
        machine.view.status_strip.click()
        assert isinstance(machine.view, Modules)
        assert machine.view.states[BoardType.CRUSHER] == BoardState.MISSING
        assert "Eingeschaltet, aber nicht erkannt." in labels(machine)
    finally:
        machine.stop()


def test_a_board_that_is_there_but_turned_off(qtbot, folders):  # pylint: disable=unused-argument
    machine = make_machine(qtbot)
    machine.config.straw_dispenser_connected = False
    try:
        log_in(machine)
        machine.tap("Module")
        assert "Erkannt, aus" in labels(machine)
    finally:
        machine.stop()


def test_the_strip_shows_the_weight(machine):
    machine.fake.set_result_for_getter("GetWeight", 12)
    log_in(machine)
    machine.wait_until(lambda: "12 g" in labels(machine))


def test_a_missing_balance_shows_no_weight(machine):
    machine.bot._context.connected_boards = []  # pylint: disable=protected-access
    log_in(machine)
    assert machine.view.board_states[BoardType.BALANCE] == BoardState.MISSING
    assert machine.view._weight_label is None  # pylint: disable=protected-access
    machine.view._request_weight()  # pylint: disable=protected-access


def test_shutting_down_asks_first(machine, monkeypatch):
    commands = []
    monkeypatch.setattr(overview, "run_command", commands.append)
    log_in(machine)
    machine.tap("Herunterfahren")
    assert "Raspberry Pi herunterfahren?" in labels(machine)
    machine.tap("Abbrechen")
    assert machine.buttons("Herunterfahren")
    assert commands == []
    machine.tap("Herunterfahren")
    machine.tap("Ja, herunterfahren")
    assert commands == ["sudo shutdown now"]


# --- the party evening's steps ------------------------------------------------------

def test_a_recipe_set_leads_to_the_bottles(machine):
    log_in(machine)
    machine.tap("1 Rezeptset")
    machine.tap("Weiter: Flaschen ›")
    assert isinstance(machine.view, Bottles)


def test_bottles_save_only_after_a_change(machine, folders):
    log_in(machine)
    machine.tap("2 Flaschen")
    assert machine.buttons("Speichern") == []
    assert "1 von 12 belegt" in labels(machine)
    machine.choose(machine.view._ingredient_widgets[1], VODKA.name)  # pylint: disable=protected-access
    assert "2 von 12 belegt" in labels(machine)
    assert machine.buttons("Weiter: Pumpen füllen ›") == []
    machine.tap("Speichern")
    saved = yaml.safe_load((folders["data"] / "ports.yaml").read_text(encoding="utf-8"))
    assert saved[1] == "vodka"
    assert machine.buttons("Speichern") == []
    machine.tap("Weiter: Pumpen füllen ›")
    assert isinstance(machine.view, Priming)


def drafts(machine):
    return machine.sent("Draft")


def test_priming_draws_from_every_used_pump(machine):
    machine.ports.update({0: GIN, 3: VODKA, 5: SIRUP})
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    assert [p for p, button in machine.view.pumps.items() if button.isEnabled()] == [0, 3, 5]
    machine.fake.sent_lines.clear()
    machine.tap(priming.ALL)
    machine.wait_until(lambda: len(drafts(machine)) == 3)
    machine.wait_idle()
    assert drafts(machine) == [f"Draft {port} {int(PRIMING_ML * ingredient.density)}"
                               for port, ingredient in [(0, GIN), (3, VODKA), (5, SIRUP)]]
    # syrup gets its own pump power
    powers = machine.sent("SetPumpPower")
    assert powers[-1] == f"SetPumpPower {machine.config.pump_power_sirup}"
    assert machine.sent("Move") == ["Move 0"]
    assert isinstance(machine.view, Priming)
    assert [machine.view.result_text(p) for p in (0, 3, 5)] == [priming.ARRIVED] * 3


def test_priming_marks_a_pump_where_nothing_arrived(machine):
    machine.ports.update({0: GIN, 1: VODKA})
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    machine.fake.script("Draft", *error("Draft", 33, 20))
    machine.tap(priming.ALL)
    machine.wait_until(lambda: len(drafts(machine)) == 2)
    machine.wait_idle()
    assert [machine.view.result_text(p) for p in (0, 1)] == [priming.NOTHING, priming.ARRIVED]


def test_priming_a_single_pump(machine):
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    assert machine.view.result_text(0) == priming.NOT_YET
    machine.view.pumps[0].click()
    machine.wait_until(lambda: drafts(machine))
    machine.wait_idle()
    assert drafts(machine) == [f"Draft 0 {int(PRIMING_ML * GIN.density)}"]


def test_priming_stops_when_the_glass_is_taken_away(machine):
    machine.ports.update({0: GIN, 1: VODKA})
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    machine.fake.script("Draft", *error("Draft", 37))
    machine.tap(priming.ALL)
    machine.wait_screen(UserMessageType.GLAS_REMOVED_WHILE_DRAFTING)
    machine.tap("OK")
    machine.wait_idle()
    assert len(drafts(machine)) == 1


def test_priming_stops_on_an_unknown_error(machine):
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    machine.fake.script("Draft", *error("Draft", 35))
    machine.tap(priming.ALL)
    machine.wait_screen(UserMessageType.UNKNOWN_ERROR)
    machine.tap("OK")
    machine.wait_idle()


def test_priming_stops_when_the_pump_power_is_refused(machine):
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    for _ in range(4):  # the first send and its retries
        machine.fake.script("SetPumpPower", "NAK SetPumpPower")
    machine.tap(priming.ALL)
    machine.wait_screen(UserMessageType.UNKNOWN_ERROR)
    machine.tap("OK")
    machine.wait_idle()
    assert drafts(machine) == []


def test_priming_waits_for_a_glass(machine):
    machine.fake.set_result_for_getter("HasGlas", 0)
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    machine.tap(priming.ALL)
    machine.wait_screen(UserMessageType.PLACE_GLAS)
    machine.tap("abbrechen")
    machine.wait_idle()
    assert drafts(machine) == []


def test_priming_can_be_aborted(machine):
    machine.ports.update({0: GIN, 1: VODKA})
    log_in(machine)
    machine.tap("3 Pumpen füllen")
    machine.fake.script("Draft", "ACK Draft", "STATUS Draft", HOLD, "ERROR Draft 41 0")
    machine.tap(priming.ALL)
    machine.wait_until(lambda: machine.buttons("Abbrechen"))
    machine.tap("Abbrechen")
    machine.wait_idle()
    assert len(drafts(machine)) == 1


def test_priming_skips_empty_ports_and_waits_while_busy(machine):
    machine.bot.start_priming([5, 0])
    machine.wait_until(lambda: drafts(machine))
    machine.wait_idle()
    assert drafts(machine) == [f"Draft 0 {int(PRIMING_ML * GIN.density)}"]
    machine.bot._is_transitioning = True  # pylint: disable=protected-access
    machine.bot.start_priming([0])
    machine.bot._is_transitioning = False  # pylint: disable=protected-access
    assert len(drafts(machine)) == 1


def test_the_cleaning_time_is_set_on_reinigen(machine, folders):
    log_in(machine)
    machine.tap("4 Reinigen")
    field = machine.view._entries[0]["widget"]  # pylint: disable=protected-access
    machine.enter_number(field, "4000")
    machine.tap("Speichern")
    machine.wait_splash("Reinigung wurde gespeichert")
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert saved["cleaning_time"] == 4000


# --- Module, System -------------------------------------------------------------------

def test_module_saves_the_boards_and_connects_again(machine, folders):
    log_in(machine)
    machine.tap("Module")
    machine.view.setting_widget("straw_dispenser_connected").setChecked(False)
    machine.enter_number(machine.view.setting_widget("ice_amount"), "120")
    machine.fake.sent_lines.clear()
    machine.tap("Speichern")
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert saved["straw_dispenser_connected"] is False and saved["ice_amount"] == 120
    machine.wait_until(lambda: machine.sent("SetSpeed"))
    machine.wait_idle()


def test_calibration_goes_back_to_module(machine):
    log_in(machine)
    machine.tap("Module")
    machine.tap("Kalibrieren")
    assert isinstance(machine.view, BalanceCalibration)
    assert machine.view.admin_location() == ["‹ Module", "/", "Waage kalibrieren"]
    machine.tap("‹ Module")
    assert isinstance(machine.view, Modules)


def test_system_reboots_and_helps_finding_faults(machine, monkeypatch, folders):
    commands, restarts = [], []
    monkeypatch.setattr(system, "run_command", commands.append)
    monkeypatch.setattr(system, "restart_barbot", lambda: restarts.append(True))
    log_in(machine)
    machine.tap("System")
    assert "Herunterfahren" not in [b.text() for b in machine.buttons()]
    machine.tap("Neu starten")
    assert commands == ["sudo reboot"]
    machine.tap("App neu starten")
    assert restarts == [True]
    # the reconnect is recorded, not run: the bot would find the fake board again at once
    # and save its address, sometimes before the file below is read
    reconnects = []
    monkeypatch.setattr(machine.bot, "reconnect", lambda: reconnects.append(True))
    machine.tap("MAC-Adresse zurücksetzen")
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert saved["mac_address"] == ""
    assert reconnects == [True]
    machine.wait_idle()
