"""GUI user flows end to end (B-021): tap through the real views and check the
commands sent to the mainboard and the files written."""
import threading
from datetime import datetime

import pytest
import yaml

from barbot.gui.view.admin import (
    AdminLogin, BalanceCalibration, Bottles, MachineSettings, Overview, RecipeSets, RemoveRecipe,
)
from barbot.gui.controls import GlasIndicator
from barbot.gui.view.user import ListRecipes, OrderRecipe, RecipeNewOrEdit, SingleIngredient
from barbot.logic.config import get_ingredient_by_identifier
from barbot.logic.core.common import UserMessageType
from barbot.logic.recipes.recipe import Recipe, RecipeItem, load_recipe_from_file
from barbot.logic.recipes.recipe_collection import RecipeCollection
from barbot.logic.recipes.recipe_set import get_recipe_set

from PyQt5 import QtWidgets

from .machine import GIN, Machine, use_temporary_data

VODKA = get_ingredient_by_identifier("vodka")


@pytest.fixture(name="folders")
def fixture_folders(monkeypatch, tmp_path):
    return use_temporary_data(monkeypatch, tmp_path)


@pytest.fixture(name="machine")
def fixture_machine(qtbot, folders):
    recipes = RecipeCollection()
    mojito = Recipe()
    mojito.name = "Mojito"
    mojito.created = datetime(2024, 1, 1)
    mojito.items = [RecipeItem(GIN, 4)]
    assert recipes.add(mojito)
    recipes.load()
    machine = Machine(qtbot, recipes=recipes)
    machine.start()
    yield machine
    machine.stop()


def recipe_file(folders, name):
    return load_recipe_from_file(str(folders["recipes"]), f"{name}.yaml")


def login(machine, password="0000"):
    machine.open_admin()
    assert isinstance(machine.view, AdminLogin)
    for digit in password:
        machine.tap(digit)
    machine.tap("Enter")


def open_calibration(machine):
    """Admin → Module → Kalibrieren (B-059)"""
    login(machine)
    machine.tap("Module")
    machine.tap("Kalibrieren")
    assert isinstance(machine.view, BalanceCalibration)


# --- user ----------------------------------------------------------------------

def test_order_a_recipe_with_ice_and_straw(machine, folders):
    assert isinstance(machine.view, ListRecipes)
    machine.tap_next_to("Mojito", "BtnOrder")
    assert isinstance(machine.view, OrderRecipe)
    ice, straw = [b for b in machine.buttons() if b.property("class") == "IconCheckButton"]
    ice.click()
    straw.click()
    machine.tap("Los!")
    machine.wait_until(lambda: machine.sent("Straw"))
    machine.wait_idle()
    assert machine.sent("Draft") == ["Draft 0 40"]
    assert machine.sent("Crush") == ["Crush 100"]
    assert machine.sent("Straw") == ["Straw"]
    orders = list(folders["orders"].iterdir())
    assert len(orders) == 1
    saved = yaml.safe_load(orders[0].read_text(encoding="utf-8"))
    assert saved[0]["recipe"] == "Mojito"
    assert saved[0]["items"] == [{"amount": 4, "ingredient": "gin"}]
    assert isinstance(machine.view, ListRecipes)


def test_order_can_be_cancelled(machine):
    machine.tap_next_to("Mojito", "BtnOrder")
    machine.tap("Abbrechen")
    assert isinstance(machine.view, ListRecipes)
    assert machine.sent("Draft") == []


def test_create_a_recipe(machine, folders):
    machine.tap("Neu")
    assert isinstance(machine.view, RecipeNewOrEdit)
    machine.type_text(machine.view._name_widget, "Gin Pur")
    ingredient, amount = machine.view._ingredient_widgets[0]
    machine.choose(ingredient, GIN.name)
    machine.choose(amount, "5")
    machine.tap("Speichern")
    assert "Neues Rezept gespeichert" in machine.splashes
    saved = recipe_file(folders, "Gin Pur")
    assert [(i.ingredient, i.amount) for i in saved.items] == [(GIN, 5)]
    machine.tap("Liste")
    assert isinstance(machine.view, ListRecipes)
    machine.tap_next_to("Gin Pur", "BtnOrder")
    assert isinstance(machine.view, OrderRecipe)


def test_create_needs_a_name(machine, folders):
    machine.tap("Neu")
    machine.type_text(machine.view._name_widget, "")
    ingredient, amount = machine.view._ingredient_widgets[0]
    machine.choose(ingredient, GIN.name)
    machine.choose(amount, "5")
    machine.tap("Speichern")
    assert machine.splashes == ["Bitte einen Namen eingeben"]
    assert sorted(p.name for p in folders["recipes"].iterdir()) == ["Mojito.yaml"]


def test_edit_a_recipe(machine, folders):
    machine.tap_next_to("Mojito", "BtnEdit")
    assert isinstance(machine.view, RecipeNewOrEdit)
    _, amount = machine.view._ingredient_widgets[0]
    machine.choose(amount, "6")
    machine.tap("Speichern")
    assert "Rezept gespeichert" in machine.splashes
    assert [i.amount for i in recipe_file(folders, "Mojito").items] == [6]
    assert sorted(p.name for p in folders["old"].iterdir()) == ["Mojito_001.yaml"]


def top_up_on_card(machine, title):
    """The top-up line on the recipe's card in the list, None if it has none (B-050)"""
    texts = [label.text() for label in card_of(machine, title).findChildren(QtWidgets.QLabel)
             if label.property("class") == "RecipeTopUp"]
    return texts[0] if texts else None


def test_add_and_remove_a_top_up(machine, folders):
    machine.tap_next_to("Mojito", "BtnEdit")
    machine.choose(machine.view._top_up_widget, "Cola")
    machine.tap("Speichern")
    assert recipe_file(folders, "Mojito").top_up.identifier == "cola"
    machine.tap("Liste")
    assert top_up_on_card(machine, "Mojito") == "+ Cola auffüllen"
    # the glass shows the cola above the gin
    glass = card_of(machine, "Mojito").findChild(GlasIndicator)
    assert [round(f.fraction, 3) for f in glass._fillings] == [round(4 / 30, 3), round(0.9 - 4 / 30, 3)]

    machine.tap_next_to("Mojito", "BtnEdit")
    assert machine.view._top_up_widget.text() == "Cola"
    machine.choose(machine.view._top_up_widget, "-")
    machine.tap("Speichern")
    assert recipe_file(folders, "Mojito").top_up is None
    machine.tap("Liste")
    assert top_up_on_card(machine, "Mojito") is None
    assert len(card_of(machine, "Mojito").findChild(GlasIndicator)._fillings) == 1


def test_single_ingredient(machine):
    machine.tap("Nachschlag")
    assert isinstance(machine.view, SingleIngredient)
    ingredient, amount = machine.view._ingredient_widget, machine.view._amount_widget
    machine.choose(ingredient, GIN.name)
    machine.choose(amount, "2")
    machine.tap("Los")
    machine.wait_until(lambda: machine.sent("Draft"))
    machine.wait_idle()
    assert machine.sent("Draft") == ["Draft 0 20"]
    assert machine.orders == 0


# --- admin ---------------------------------------------------------------------

def test_admin_login(machine):
    login(machine, "1234")
    assert isinstance(machine.view, AdminLogin)
    login(machine)
    assert isinstance(machine.view, Overview)


def test_delete_a_recipe(machine, folders):
    login(machine)
    machine.tap("Rezepte")
    assert isinstance(machine.view, RemoveRecipe)
    machine.tap_next_to("Mojito", None)
    machine.tap("Abbrechen")
    assert recipe_file(folders, "Mojito") is not None
    machine.tap_next_to("Mojito", None)
    machine.tap("Löschen")
    assert list(folders["recipes"].iterdir()) == []
    assert sorted(p.name for p in folders["old"].iterdir()) == ["Mojito_001.yaml"]
    assert machine.recipes._recipes == []


def test_tare_the_balance(machine, folders):
    open_calibration(machine)
    machine.fake.set_result_for_getter("GetWeight", 5)
    machine.tap("Tara")
    machine.tap("OK")
    machine.wait_splash("Kalibrierung wurde gespeichert")
    expected = -119.1 + 5 * -1040
    machine.wait_until(lambda: machine.sent("SetBalanceOffset"))
    assert machine.sent("SetBalanceOffset") == [f"SetBalanceOffset {int(expected)}"]
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert saved["balance_offset"] == pytest.approx(expected)
    assert saved["balance_calibration"] == -1040


def test_calibrate_the_balance(machine, folders):
    open_calibration(machine)
    machine.fake.set_result_for_getter("GetWeight", 0)
    machine.tap("Kalibrieren")
    machine.tap("OK")
    machine.wait_until(lambda: machine.view._dialog_enter_weight.isVisibleTo(machine.view))
    assert machine.view.weight_widget.text() in ("", "0")
    for digit in "200":
        machine.tap(digit)
    assert machine.view.weight_widget.text() == "200"
    # the glass with 200 g reads as 220 g with the old calibration
    machine.fake.set_result_for_getter("GetWeight", 220)
    machine.tap("OK")
    machine.wait_splash("Kalibrierung gespeichert")
    machine.wait_until(lambda: machine.sent("SetBalanceCalibration"))
    assert machine.sent("SetBalanceCalibration") == ["SetBalanceCalibration -1144"]
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert saved["balance_calibration"] == pytest.approx(-1144)


def test_clean_the_left_half(machine):
    login(machine)
    machine.tap("4 Reinigen")
    machine.tap("Reinigen linke Hälfte")
    machine.wait_screen(UserMessageType.CLEANING_ADAPTER)
    machine.tap("Ja")
    machine.wait_until(lambda: len(machine.sent("Clean")) == 6)
    machine.wait_idle()
    assert machine.sent("Clean") == [f"Clean {port} 3000" for port in range(6)]


def test_clean_a_single_port(machine):
    login(machine)
    machine.tap("4 Reinigen")
    machine.tap("12")
    machine.wait_screen(UserMessageType.CLEANING_ADAPTER)
    machine.tap("Ja")
    machine.wait_until(lambda: machine.sent("Clean"))
    machine.wait_idle()
    assert machine.sent("Clean") == ["Clean 11 3000"]


def test_set_up_the_ports(machine, folders):
    login(machine)
    machine.tap("2 Flaschen")
    assert isinstance(machine.view, Bottles)
    machine.choose(machine.view._ingredient_widgets[1], VODKA.name)
    machine.tap("Speichern")
    assert machine.splashes[-1] == "Flaschen wurden gespeichert."
    saved = yaml.safe_load((folders["data"] / "ports.yaml").read_text(encoding="utf-8"))
    assert saved[0] == "gin" and saved[1] == "vodka"
    # the same ingredient twice is refused, the file stays
    machine.choose(machine.view._ingredient_widgets[2], GIN.name)
    machine.tap("Speichern")
    assert machine.splashes[-1].startswith("Jede Zutat darf nur einer")
    assert yaml.safe_load((folders["data"] / "ports.yaml").read_text(encoding="utf-8")) == saved


def test_change_a_setting(machine, folders):
    login(machine)
    machine.tap("Maschine")
    assert isinstance(machine.view, MachineSettings)
    speed = next(e["widget"] for e in machine.view._entries if e["setting"] == "max_speed")
    machine.enter_number(speed, "150")
    assert speed.value() == 150
    machine.fake.sent_lines.clear()
    machine.tap("Speichern")
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert saved["max_speed"] == 150
    # the bot reconnects and sends the new value to the mainboard
    machine.wait_until(lambda: "SetSpeed 150" in machine.fake.sent_lines)
    machine.wait_idle()


def test_calibrate_twice_starts_with_no_weight(machine):
    open_calibration(machine)
    machine.fake.set_result_for_getter("GetWeight", 0)
    for weight in ("200", "100"):
        machine.tap("Kalibrieren")
        machine.tap("OK")
        machine.wait_until(lambda: machine.view._dialog_enter_weight.isVisibleTo(machine.view))
        # not the weight entered the time before
        assert machine.view.weight_widget.text() in ("", "0")
        for digit in weight:
            machine.tap(digit)
        assert machine.view.weight_widget.text() == weight
        machine.fake.set_result_for_getter("GetWeight", int(weight))
        machine.tap("OK")
        machine.wait_until(lambda: machine.view._dialog_calibration_buttons.isVisibleTo(machine.view))


@pytest.mark.parametrize("view_class, method", [
    (BalanceCalibration, "_show_dialog_enter_weight"),
    (Overview, "_set_weight_label"),
])
def test_weight_updates_the_screen_in_the_gui_thread(machine, monkeypatch, view_class, method):
    # Qt widgets may only be touched from the GUI thread; the weight is read
    # by the bot thread
    threads = []
    original = getattr(view_class, method)

    def record(self, *args):
        threads.append(threading.current_thread())
        return original(self, *args)
    monkeypatch.setattr(view_class, method, record)
    machine.fake.set_result_for_getter("GetWeight", 0)
    if view_class is BalanceCalibration:
        open_calibration(machine)
        machine.tap("Kalibrieren")
        machine.tap("OK")
    else:
        login(machine)
    machine.wait_until(lambda: threads)
    assert all(thread is threading.main_thread() for thread in threads), threads


# --- recipe sets (B-049) ---------------------------------------------------------

def labels(machine) -> list:
    return [label.text() for label in machine.view.findChildren(QtWidgets.QLabel)
            if label.isVisibleTo(machine.view)]


def test_switch_the_recipe_set(machine, folders):
    login(machine)
    machine.tap("1 Rezeptset")
    assert isinstance(machine.view, RecipeSets)
    assert machine.buttons("Standard (aktiv)")
    party = get_recipe_set("party-set")
    machine.tap("Party")
    shown = labels(machine)
    assert "Zusätzlich von Hand: Rum-Aroma" in shown
    # gin is not in the set: its port gets the set's first ingredient, the empty ones the others
    # every port is listed, the changed ones say what they replace
    assert "Belegung (11 Positionen ändern sich):" in shown
    assert f"Position 1: {party.pumps[0].name} (statt {GIN.name})" in shown
    assert f"Position 2: {party.pumps[1].name} (neu)" in shown
    assert "Position 12: leer" in shown
    machine.tap("Abbrechen")
    assert machine.buttons("Party") and not any(t.startswith("Belegung") for t in labels(machine))
    assert machine.bot.ports.ingredient_at_port(0) == GIN

    machine.tap("Party")
    machine.tap("Wechseln")
    assert machine.splashes[-1] == "Rezeptset 'Party' ist aktiv."
    assert machine.buttons("Party (aktiv)") and machine.buttons("Standard")
    saved = yaml.safe_load((folders["data"] / "ports.yaml").read_text(encoding="utf-8"))
    assert [saved[port] for port in range(len(party.pumps))] == [i.identifier for i in party.pumps]
    config = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert config["recipe_set"] == "party-set"
    # the set's recipes are shown read-only, the user's own recipe stays
    names = {(r.name, r.is_fixed) for r in machine.recipes._recipes}
    assert ("Mai Tai", True) in names and ("Mojito", False) in names
    assert recipe_file(folders, "Mojito") is not None

    # the same set again: nothing to swap
    machine.tap("Party (aktiv)")
    shown = labels(machine)
    assert "Belegung (alles ist schon angeschlossen):" in shown
    assert f"Position 1: {party.pumps[0].name}" in shown
    machine.tap("Abbrechen")


def test_a_smaller_set_empties_a_port(machine, folders):
    login(machine)
    machine.tap("1 Rezeptset")
    machine.tap("Standard (aktiv)")
    machine.tap("Wechseln")
    machine.tap("Party")
    assert any(text.startswith("Position 12: leer (statt ") for text in labels(machine))
    machine.tap("Wechseln")
    saved = yaml.safe_load((folders["data"] / "ports.yaml").read_text(encoding="utf-8"))
    assert sum(1 for value in saved.values() if value) == len(get_recipe_set("party-set").pumps)


@pytest.fixture(name="set_machine")
def fixture_set_machine(qtbot, folders):
    """The machine with the recipes of the party set and the user's Mojito"""
    recipes = RecipeCollection(get_recipe_set("party-set").directory)
    mojito = Recipe()
    mojito.name = "Mojito"
    mojito.created = datetime(2024, 1, 1)
    mojito.items = [RecipeItem(GIN, 4)]
    assert recipes.add(mojito)
    recipes.load()
    machine = Machine(qtbot, recipes=recipes)
    machine.start()
    yield machine
    machine.stop()


def show_all_recipes(machine):
    """Untick "Nur verfügbare"; the rebuilt list shows once Qt processed its events"""
    for checkbox in machine.view.findChildren(QtWidgets.QCheckBox):
        if checkbox.text() == "Nur verfügbare":
            checkbox.setChecked(False)
    QtWidgets.QApplication.processEvents()


def card_of(machine, title):
    """The card of the recipe with this title in the list"""
    for label in machine.view.findChildren(QtWidgets.QLabel):
        if label.text() == title and label.property("class") == "RecipeTitle":
            card = label
            while card.property("class") != "RecipeCard":
                card = card.parentWidget()
            return card
    raise AssertionError(f"no recipe {title!r} on the screen")


def origin_next_to(machine, title):
    """ "Standard" when the recipe's title has the book (it comes with the set), else "Eigenes" """
    row = next(l for l in card_of(machine, title).findChildren(QtWidgets.QLabel)
               if l.text() == title).parentWidget()
    marks = [l for l in row.findChildren(QtWidgets.QLabel) if l.property("class") == "RecipeOrigin"]
    if marks:
        assert not marks[0].pixmap().isNull()
        return "Standard"
    return "Eigenes"


def test_set_recipes_are_marked_and_saved_as_own_when_changed(set_machine, folders):
    machine = set_machine
    show_all_recipes(machine)
    assert origin_next_to(machine, "Mai Tai") == "Standard"
    assert origin_next_to(machine, "Mojito") == "Eigenes"
    machine.tap_next_to("Mai Tai", "BtnEdit")
    assert isinstance(machine.view, RecipeNewOrEdit)
    assert "Standardrezept: Änderungen werden als eigenes Rezept gespeichert." in labels(machine)
    _, amount = machine.view._ingredient_widgets[0]
    machine.choose(amount, "1")
    machine.tap("Speichern")
    assert "Rezept gespeichert" in machine.splashes
    assert recipe_file(folders, "Mai Tai").items[0].amount == 1
    assert list(folders["old"].iterdir()) == []
    machine.tap("Liste")
    show_all_recipes(machine)
    assert origin_next_to(machine, "Mai Tai") == "Eigenes"


def test_set_recipes_cannot_be_deleted(set_machine):
    machine = set_machine
    login(machine)
    machine.tap("Rezepte")
    titles = [label.text() for label in machine.view.findChildren(QtWidgets.QLabel)
              if label.property("class") == "RecipeTitle"]
    assert titles == ["Mojito"]


def test_a_set_without_hand_ingredients_says_nothing_about_them(machine, monkeypatch):
    from barbot.gui.view.admin import recipe_sets
    from barbot.logic.recipes.recipe_set import RecipeSet
    only_gin = RecipeSet("gin-set", "Nur Gin", "Gin pur", "", [GIN], "")
    monkeypatch.setattr(recipe_sets, "get_recipe_sets", lambda: [only_gin])
    login(machine)
    machine.tap("1 Rezeptset")
    machine.tap("Nur Gin")
    shown = labels(machine)
    assert "Belegung (alles ist schon angeschlossen):" in shown
    assert not any(text.startswith("Zusätzlich von Hand") for text in shown)


def test_an_unknown_set_in_the_config_shows_the_default_as_active(machine):
    machine.config.recipe_set = "weg-set"
    login(machine)
    machine.tap("1 Rezeptset")
    assert machine.buttons("Standard (aktiv)")
