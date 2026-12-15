"""Dialog table (B-020): mainboard situation -> message on the screen -> text and
buttons -> what the pressed button does next.

Every row drives the real BarBot and MainWindow; below them the scriptable fake
mainboard (B-018) plays the situation, and the state machine's own waits run in
simulated time.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Union

import pytest

from barbot.firmware import BundledFirmware
from barbot.logic.communication import BoardType
from barbot.logic.communication.connection.mockup import HOLD
from barbot.logic.config import barbot_config, get_ingredient_by_identifier, get_top_up
from barbot.logic.core.common import BarBotStateEnum, MixingOptions, UserMessageType
from barbot.logic.recipes.recipe import Recipe, RecipeItem

from .machine import ALL_BOARDS, GIN, WAIT_MS, Machine, shown, use_temporary_data

STIR = get_ingredient_by_identifier("ruehren")
SUGAR = get_ingredient_by_identifier("zucker")


def make_recipe(*items, post_instruction="", top_up=None):
    recipe = Recipe()
    recipe.name = "Test"
    recipe.items = list(items) or [RecipeItem(GIN, 2)]
    recipe.post_instruction = post_instruction
    recipe.top_up = top_up
    return recipe


@pytest.fixture(name="machine_factory")
def fixture_machine_factory(qtbot, monkeypatch, tmp_path):
    use_temporary_data(monkeypatch, tmp_path)
    machines = []

    def factory(boards=ALL_BOARDS):
        machine = Machine(qtbot, boards)
        machines.append(machine)
        return machine
    yield factory
    for machine in machines:
        machine.stop()


# --- the table -------------------------------------------------------------

@dataclass
class Row:
    """One dialog: how it comes up, what it shows, what the user does, what follows"""
    name: str
    message: UserMessageType
    text: str                                   # part of the text on the screen
    buttons: List[str]                          # all buttons, in order
    trigger: Callable[[Machine], None]          # scripts the board and starts something
    press: Union[str, Callable[[Machine], None], None]  # button text, an action, or nothing
    then: Callable[[Machine], None]             # what happened afterwards
    boards: List[BoardType] = field(default_factory=lambda: list(ALL_BOARDS))
    at_startup: bool = False


def mix(*items, **options):
    return lambda m: m.bot.start_mixing(MixingOptions(make_recipe(*items), **options))


def scripted(command, *answers, start):
    def trigger(m):
        m.fake.script(command, *answers)
        start(m)
    return trigger


def error(command, code, parameter=0):
    return (f"ACK {command}", f"STATUS {command}", f"ERROR {command} {code} {parameter}")


def idle_and(*checks):
    def then(m):
        m.wait_idle()
        for check in checks:
            check(m)
    return then


def sent_count(command, count):
    def check(m):
        assert len(m.sent(command)) == count, m.fake.sent_lines
    return check


def sent_line(line):
    def check(m):
        assert line in m.fake.sent_lines, m.fake.sent_lines
    return check


def orders(count):
    def check(m):
        assert m.orders == count
    return check


def no_done_message(m):
    assert UserMessageType.MIXING_DONE_REMOVE_GLAS not in [s[0] for s in m.screens]


def place_glass(m):
    m.fake.set_result_for_getter("HasGlas", 1)


def board_missing(board, text):
    return Row(f"board_missing_{board.name.lower()}",
               getattr(UserMessageType, f"BOARD_NOT_CONNECTED_{board.name}"), text, ["OK"],
               trigger=lambda m: None, press="OK",
               then=idle_and(sent_line("SetSpeed 200")),
               boards=[b for b in ALL_BOARDS if b != board], at_startup=True)


FIRMWARE_IMAGE = b"new firmware"


def update_firmware(m):
    """Install a firmware image as v4.8.0; the fake board reports that version after the restart"""
    path = Path(barbot_config.data_directory) / "mainboard_ota.bin"
    path.write_bytes(FIRMWARE_IMAGE)
    m.fake.firmware_version_after_update = 40800
    m.bot.start_firmware_update(BundledFirmware(path, "v4.8.0"))


def firmware_installed(m):
    assert m.fake.updated_image == FIRMWARE_IMAGE
    assert str(m.bot.mainboard_firmware_version) == "v4.8.0"


ROWS = [
    Row("mixing_no_message", UserMessageType.NONE, "'Test'\nwird gemischt.", ["Abbrechen"],
        trigger=scripted("Draft", "ACK Draft", "STATUS Draft", HOLD, "ERROR Draft 41 0", start=mix()),
        press="Abbrechen",
        then=idle_and(sent_line("ABORT"), orders(0))),
    Row("mixing_done", UserMessageType.MIXING_DONE_REMOVE_GLAS, "Der Cocktail ist fertig gemischt", [],
        trigger=mix(), press=None,
        then=idle_and(sent_count("Draft", 1), sent_line("PlatformLED 0"), orders(1))),
    Row("mixing_done_with_instruction", UserMessageType.MIXING_DONE_REMOVE_GLAS, "Mit Soda auffüllen", [],
        trigger=lambda m: m.bot.start_mixing(MixingOptions(
            make_recipe(post_instruction="Mit Soda auffüllen"))),
        press=None, then=idle_and(orders(1))),
    Row("mixing_done_with_top_up", UserMessageType.MIXING_DONE_REMOVE_GLAS,
        "Mit Cola auffüllen", [],
        trigger=lambda m: m.bot.start_mixing(MixingOptions(
            make_recipe(post_instruction="Glasrand mit Salz", top_up=get_top_up("cola")))),
        press=None, then=idle_and(orders(1))),
    Row("place_glass_cancel", UserMessageType.PLACE_GLAS, "Bitte ein Glas", ["abbrechen"],
        trigger=lambda m: (m.fake.set_result_for_getter("HasGlas", 0), mix()(m)),
        press="abbrechen",
        then=idle_and(sent_count("Draft", 0), orders(0))),
    Row("place_glass_placed", UserMessageType.PLACE_GLAS, "Bitte ein Glas", ["abbrechen"],
        trigger=lambda m: (m.fake.set_result_for_getter("HasGlas", 0), mix()(m)),
        press=place_glass,
        then=idle_and(sent_count("Draft", 1), orders(1))),
    Row("ingredient_empty_retry", UserMessageType.INGREDIENT_EMPTY,
        "Die Zutat 'Gin' auf Position 1 ist leer.", ["Cocktail\nabbrechen", "Erneut\nversuchen"],
        trigger=scripted("Draft", *error("Draft", 33, 15), start=mix()),
        press="Erneut\nversuchen",
        then=idle_and(sent_line("Draft 0 15"), orders(1))),
    Row("ingredient_empty_cancel", UserMessageType.INGREDIENT_EMPTY,
        "Die Zutat 'Gin' auf Position 1 ist leer.", ["Cocktail\nabbrechen", "Erneut\nversuchen"],
        trigger=scripted("Draft", *error("Draft", 33, 15), start=mix()),
        press="Cocktail\nabbrechen",
        then=idle_and(sent_count("Draft", 1), sent_line("Move 0"), orders(0), no_done_message)),
    Row("ingredient_empty_cancel_skips_ice_and_straw", UserMessageType.INGREDIENT_EMPTY,
        "Die Zutat 'Gin' auf Position 1 ist leer.", ["Cocktail\nabbrechen", "Erneut\nversuchen"],
        trigger=scripted("Draft", *error("Draft", 33, 15), start=mix(add_ice=True, add_straw=True)),
        press="Cocktail\nabbrechen",
        then=idle_and(sent_count("Crush", 0), sent_count("Straw", 0), orders(0), no_done_message)),
    Row("sugar_empty", UserMessageType.INGREDIENT_EMPTY, "Zucker ist leer. Bitte nachfüllen.",
        ["Cocktail\nabbrechen", "Erneut\nversuchen"],
        trigger=scripted("Sugar", *error("Sugar", 33, 2),
                         start=lambda m: m.bot.start_single_ingredient(RecipeItem(SUGAR, 1))),
        press="Erneut\nversuchen",
        then=idle_and(sent_line("Sugar 2"))),
    Row("straws_empty_retry", UserMessageType.STRAWS_EMPTY, "Strohhalm konnte nicht hinzugefügt werden.",
        ["Egal", "Erneut versuchen"],
        trigger=scripted("Straw", *error("Straw", 36), start=lambda m: m.bot.start_straw()),
        press="Erneut versuchen",
        then=idle_and(sent_count("Straw", 2))),
    Row("straws_empty_dont_care", UserMessageType.STRAWS_EMPTY, "Strohhalm konnte nicht hinzugefügt werden.",
        ["Egal", "Erneut versuchen"],
        trigger=scripted("Straw", *error("Straw", 36), start=lambda m: m.bot.start_straw()),
        press="Egal",
        then=idle_and(sent_count("Straw", 1))),
    Row("cleaning_adapter_yes", UserMessageType.CLEANING_ADAPTER, "Reinigungsadapter", ["Ja", "Abbrechen"],
        trigger=lambda m: m.bot.start_cleaning(0), press="Ja",
        then=idle_and(sent_line("Clean 0 3000"))),
    Row("cleaning_adapter_cancel", UserMessageType.CLEANING_ADAPTER, "Reinigungsadapter", ["Ja", "Abbrechen"],
        trigger=lambda m: m.bot.start_cleaning(0), press="Abbrechen",
        then=idle_and(sent_count("Clean", 0))),
    Row("ice_empty_retry", UserMessageType.ICE_EMPTY, "Eis konnte nicht hinzugefügt werden.",
        ["Eis weg lassen", "Erneut versuchen"],
        trigger=scripted("Crush", *error("Crush", 33, 40), start=lambda m: m.bot.start_crushing()),
        press="Erneut versuchen",
        then=idle_and(sent_line("Crush 40"))),
    Row("ice_empty_skip", UserMessageType.ICE_EMPTY, "Eis konnte nicht hinzugefügt werden.",
        ["Eis weg lassen", "Erneut versuchen"],
        trigger=scripted("Crush", *error("Crush", 33, 40), start=lambda m: m.bot.start_crushing()),
        press="Eis weg lassen",
        then=idle_and(sent_count("Crush", 1))),
    Row("i2c_error", UserMessageType.I2C_ERROR, "Kommunikationsfehler", ["OK"],
        trigger=scripted("Crush", *error("Crush", 35), start=lambda m: m.bot.start_crushing()),
        press="OK", then=idle_and(sent_count("Crush", 1))),
    Row("unknown_error", UserMessageType.UNKNOWN_ERROR, "unbekannter Fehler", ["OK"],
        trigger=scripted("Draft", *error("Draft", 35), start=mix(RecipeItem(GIN, 2), RecipeItem(GIN, 3))),
        press="OK",
        then=idle_and(sent_count("Draft", 1), sent_line("Move 0"), orders(0), no_done_message)),
    Row("glass_removed_while_drafting", UserMessageType.GLAS_REMOVED_WHILE_DRAFTING,
        "Das Glas wurde während des Mischens entfernt!", ["OK"],
        trigger=scripted("Draft", *error("Draft", 37), start=mix(RecipeItem(GIN, 2), RecipeItem(GIN, 3))),
        press="OK",
        then=idle_and(sent_count("Draft", 1), sent_line("Move 0"), orders(0), no_done_message)),
    Row("crusher_cover_open", UserMessageType.CRUSHER_COVER_OPEN, "Deckel des Eiscrushers",
        ["Eis weg lassen", "Erneut versuchen"],
        trigger=scripted("Crush", *error("Crush", 39, 60), start=lambda m: m.bot.start_crushing()),
        press="Erneut versuchen", then=idle_and(sent_line("Crush 60"))),
    Row("crusher_timeout", UserMessageType.CRUSHER_TIMEOUT, "zu lange gedauert",
        ["Eis weg lassen", "Erneut versuchen"],
        trigger=scripted("Crush", *error("Crush", 40, 60), start=lambda m: m.bot.start_crushing()),
        press="Eis weg lassen", then=idle_and(sent_count("Crush", 1))),
    Row("firmware_update_done", UserMessageType.FIRMWARE_UPDATE_DONE, "Die Firmware v4.8.0 ist installiert.",
        ["OK"], trigger=update_firmware, press="OK",
        # the board restarted: the settings are sent again
        then=idle_and(firmware_installed, sent_line(f"UpdateFirmware {len(FIRMWARE_IMAGE)}"),
                      sent_line("SetSpeed 200"))),
    Row("firmware_update_failed", UserMessageType.FIRMWARE_UPDATE_FAILED, "Firmware-Update hat nicht geklappt",
        ["OK"], trigger=scripted("UpdateFirmware", "NAK UpdateFirmware", start=update_firmware), press="OK",
        then=idle_and(sent_count("UpdateFirmware", 1), sent_count("SetSpeed", 0))),
    board_missing(BoardType.BALANCE, "Waage konnte nicht gefunden werden."),
    board_missing(BoardType.MIXER, "Mixer konnte nicht gefunden werden."),
    board_missing(BoardType.STRAW, "Strohhalm dispenser konnte nicht gefunden werden."),
    board_missing(BoardType.CRUSHER, "Eis Crusher konnte nicht gefunden werden."),
    board_missing(BoardType.SUGAR, "Zuckerdosierer konnte nicht gefunden werden."),
]


def test_every_message_has_a_row():
    assert {row.message for row in ROWS} == set(UserMessageType)


def test_row_names_are_unique():
    assert len({row.name for row in ROWS}) == len(ROWS)


@pytest.mark.parametrize("row", ROWS, ids=lambda row: row.name)
def test_dialog(machine_factory, row):
    machine = machine_factory(row.boards)
    if row.at_startup:
        machine.start(wait_idle=False)
    else:
        machine.start()
        row.trigger(machine)
    if row.message == UserMessageType.NONE:
        machine.qtbot.waitUntil(lambda: bool(machine.sent("Draft")), timeout=WAIT_MS)
        machine.qtbot.waitUntil(lambda: shown(machine.window)[1] == row.buttons, timeout=WAIT_MS)
        texts, buttons = shown(machine.window)
    else:
        texts, buttons = machine.wait_screen(row.message)
    assert any(row.text in text for text in texts), texts
    assert buttons == row.buttons
    if isinstance(row.press, str):
        machine.tap(row.press)
    elif row.press is not None:
        row.press(machine)
    row.then(machine)
    assert machine.bot.state == BarBotStateEnum.IDLE


# --- abort at every step -----------------------------------------------------

ABORTS = {
    # step: (command held while running, how to start, commands that must not follow)
    "draft": ("Draft", mix(RecipeItem(GIN, 2), RecipeItem(GIN, 3)), ["Mix"]),
    "stir": ("Mix", mix(RecipeItem(GIN, 2), RecipeItem(STIR, 1), RecipeItem(GIN, 3)), []),
    "ice": ("Crush", mix(add_ice=True, add_straw=True), ["Straw"]),
    "straw": ("Straw", mix(add_straw=True), []),
    "cleaning": ("Clean", lambda m: m.bot.start_cleaning_cycle([0, 1]), []),
}


@pytest.mark.parametrize("step", sorted(ABORTS))
def test_abort(machine_factory, step):
    command, start, never = ABORTS[step]
    machine = machine_factory()
    machine.start()
    machine.fake.script(command, f"ACK {command}", f"STATUS {command}", HOLD, f"ERROR {command} 41 0")
    start(machine)
    if step == "cleaning":
        machine.wait_screen(UserMessageType.CLEANING_ADAPTER)
        machine.tap("Ja")
    machine.qtbot.waitUntil(lambda: bool(machine.sent(command)), timeout=WAIT_MS)
    machine.qtbot.waitUntil(lambda: "Abbrechen" in shown(machine.window)[1], timeout=WAIT_MS)
    machine.tap("Abbrechen")
    machine.wait_idle()
    assert "ABORT" in machine.fake.sent_lines
    assert len(machine.sent(command)) == 1, machine.fake.sent_lines
    for other in never:
        assert machine.sent(other) == [], machine.fake.sent_lines
    assert machine.orders == 0
    # the aborted mixing doesn't say it is done
    assert UserMessageType.MIXING_DONE_REMOVE_GLAS not in [s[0] for s in machine.screens]
