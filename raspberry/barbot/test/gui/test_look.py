"""The look of the GUI (B-044, issue #38): the navigation marks the page shown,
pages don't repeat the name the navigation already shows, and every image and
font the stylesheet and the views use exists."""
import logging
import re
from datetime import datetime
from pathlib import Path

import pytest
from PyQt5 import QtWidgets

from barbot.gui import common
from barbot.gui.view.admin import Overview
from barbot.gui.view.user import ListRecipes, RecipeNewOrEdit, SingleIngredient
from barbot.gui.view.user.statistics import Statistics
from barbot.logic.recipes.recipe import Recipe, RecipeItem
from barbot.logic.recipes.recipe_collection import RecipeCollection

from .machine import GIN, Machine, use_temporary_data

GUI = Path(common.__file__).parent
ASSET = GUI / "asset"
PAGES = [("Liste", ListRecipes), ("Neu", RecipeNewOrEdit),
         ("Nachschlag", SingleIngredient), ("Statistik", Statistics)]


@pytest.fixture(name="machine")
def fixture_machine(qtbot, monkeypatch, tmp_path):
    use_temporary_data(monkeypatch, tmp_path)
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


def marked(view) -> list:
    """Texts of the navigation buttons marked as the page shown"""
    return [b.text() for b in view.navigation.findChildren(QtWidgets.QPushButton)
            if b.property("active") == "true"]


def headlines(view) -> list:
    return [label.text() for label in view.findChildren(QtWidgets.QLabel)
            if label.property("class") == "Headline" and label.isVisibleTo(view)]


# --- navigation ----------------------------------------------------------------

@pytest.mark.parametrize("text, view_class", PAGES)
def test_navigation_marks_the_page_shown(machine, text, view_class):
    machine.tap(text)
    assert isinstance(machine.view, view_class)
    assert machine.view.current_navigation_item() is view_class
    assert marked(machine.view) == [text]


def test_the_first_page_is_marked(machine):
    assert isinstance(machine.view, ListRecipes)
    assert marked(machine.view) == ["Liste"]


@pytest.mark.parametrize("text, view_class", PAGES)
def test_pages_dont_repeat_their_name(machine, text, view_class):
    machine.tap(text)
    assert headlines(machine.view) == []


def test_editing_a_recipe_marks_no_page(machine):
    machine.tap_next_to("Mojito", "BtnEdit")
    assert isinstance(machine.view, RecipeNewOrEdit)
    assert machine.view.current_navigation_item() is None
    assert marked(machine.view) == []
    assert headlines(machine.view) == ["Rezept bearbeiten"]


# the entries of the admin home (B-060) and the titles their pages show
ADMIN_PAGES = ["1 Rezeptset", "2 Flaschen", "3 Pumpen füllen", "4 Reinigen", "Module", "Licht && Bildschirm",
               "Maschine", "Rezepte", "Updates", "System"]
ADMIN_TITLES = {"1 Rezeptset": "Rezeptset", "2 Flaschen": "Flaschen", "3 Pumpen füllen": "Pumpen füllen",
                "4 Reinigen": "Reinigen", "Licht && Bildschirm": "Licht & Bildschirm"}


def open_admin_overview(machine):
    machine.open_admin()
    log_in(machine)


def navigation_texts(view) -> list:
    return [b.text() for b in view.navigation.findChildren(QtWidgets.QPushButton)
            if b.isVisibleTo(view)]


def test_the_admin_bar_replaces_the_navigation(machine):
    """The admin area shows its own bar, not the user pages it has nothing to do with"""
    machine.open_admin()
    assert navigation_texts(machine.view) == ["Beenden ✕"]
    assert machine.view.admin_location() == ["Admin"]
    assert headlines(machine.view) == []  # the bar says it already
    assert not machine.view.has_fixed_area()
    log_in(machine)
    assert marked(machine.view) == []
    assert navigation_texts(machine.view) == ["Beenden ✕"]
    assert machine.view.admin_location() == ["Admin"]
    assert headlines(machine.view) == []


def log_in(machine):
    for digit in "0000":
        machine.tap(digit)
    machine.tap("Enter")
    assert isinstance(machine.view, Overview)


@pytest.mark.parametrize("page", ADMIN_PAGES)
def test_admin_pages_show_where_they_are(machine, page):
    """'‹ Admin / <page>' in the admin bar instead of a title and an "Übersicht"
    button, and '‹ Admin' goes back to the overview"""
    open_admin_overview(machine)
    machine.tap(page)
    assert not isinstance(machine.view, Overview)
    assert machine.view.admin_location() == ["‹ Admin", "/", ADMIN_TITLES.get(page, page)]
    assert headlines(machine.view) == []
    assert machine.buttons("Übersicht") == []
    machine.tap("‹ Admin")
    assert isinstance(machine.view, Overview)


@pytest.mark.parametrize("page", [None] + ADMIN_PAGES)
def test_leaving_the_admin_area(machine, page):
    open_admin_overview(machine)
    if page is not None:
        machine.tap(page)
    machine.tap("Beenden ✕")
    assert isinstance(machine.view, ListRecipes)
    assert marked(machine.view) == ["Liste"]


# --- the fixed part above the scrolled content (B-053) ---------------------------

def top_edge(view) -> bool:
    """Whether the scrolled content has the edge below the fixed part"""
    return view.findChild(QtWidgets.QScrollArea).property("fixedAbove") == "true"


@pytest.mark.parametrize("text, view_class", PAGES)
def test_only_a_page_with_a_fixed_part_has_the_edge(machine, text, view_class):
    """The list's filters stay above the recipes, behind an edge; the other pages
    start right below the navigation, with no empty gap and no line"""
    machine.tap(text)
    fixed = text == "Liste"
    assert machine.view.has_fixed_area() == fixed
    assert top_edge(machine.view) == fixed


@pytest.mark.parametrize("page", [None] + ADMIN_PAGES)
def test_admin_pages_have_no_edge(machine, page):
    open_admin_overview(machine)
    if page:
        machine.tap(page)
    assert not machine.view.has_fixed_area()
    assert not top_edge(machine.view)


def test_titles_outside_the_navigation_get_the_edge(machine):
    machine.tap_next_to("Mojito", "BtnEdit")
    assert headlines(machine.view) == ["Rezept bearbeiten"]
    assert machine.view.has_fixed_area()
    assert top_edge(machine.view)


def test_the_edge_follows_what_the_fixed_part_shows(machine):
    machine.tap("Statistik")
    view = machine.view
    view._add_title_to_fixed_content("Später")  # pylint: disable=protected-access
    assert view.has_fixed_area() and top_edge(view)
    title = [label for label in view.findChildren(QtWidgets.QLabel) if label.text() == "Später"][0]
    title.hide()
    machine.qtbot.waitUntil(lambda: not view.has_fixed_area())
    assert not top_edge(view)
    title.show()
    machine.qtbot.waitUntil(view.has_fixed_area)
    assert top_edge(view)


def test_navigation_is_engraved_into_the_header(machine):
    for button in machine.view.navigation.findChildren(QtWidgets.QPushButton):
        assert button.property("class") == "NavButton"
        assert isinstance(button.graphicsEffect(), QtWidgets.QGraphicsDropShadowEffect)


def test_recipes_are_cards_with_a_mix_button(machine):
    cards = [w for w in machine.view.findChildren(QtWidgets.QWidget)
             if w.property("class") == "RecipeCard"]
    assert len(cards) == 1
    order = [b for b in cards[0].findChildren(QtWidgets.QPushButton)
             if b.property("class") == "BtnOrder"]
    assert [b.text() for b in order] == ["Mixen"]


# --- assets --------------------------------------------------------------------

def test_every_image_in_the_stylesheet_exists():
    stylesheet = (ASSET / "main.qss").read_text(encoding="utf-8")
    images = re.findall(r'url\("#iconpath#/([^"]+)"\)', stylesheet)
    assert "Background.png" in images
    assert [name for name in images if not (ASSET / name).is_file()] == []


def test_every_icon_the_views_use_exists():
    names = set()
    for source in GUI.rglob("*.py"):
        names.update(re.findall(r'"([\w-]+\.png)"', source.read_text(encoding="utf-8")))
    assert "edit.png" in names
    assert sorted(name for name in names if not (ASSET / name).is_file()) == []


def test_the_bundled_font_is_loaded(qtbot):
    assert "Inter" in common.load_fonts()
    # a second call (a new main window) doesn't load the files again
    assert common.load_fonts() == ["Inter"]


def test_a_broken_font_file_is_skipped(qtbot, monkeypatch, tmp_path, caplog):
    (tmp_path / "fonts").mkdir()
    (tmp_path / "fonts" / "Broken.otf").write_bytes(b"not a font")
    monkeypatch.setattr(common, "css_path", lambda: str(tmp_path))
    monkeypatch.setattr(common, "_loaded_fonts", {})
    with caplog.at_level(logging.WARNING):
        assert common.load_fonts() == []
    assert "Could not load the font Broken.otf" in caplog.text


# the Pi drew the old "Vorherige Version … wiederherstellen" a little wider than the tests,
# and the page scrolled sideways: keep some room
WIDTH_RESERVE_PX = 24


def fits_the_width(view) -> bool:
    """The page's content needs no sideways scrolling, with room to spare"""
    scroller = view.findChild(QtWidgets.QScrollArea)
    return scroller.widget().minimumSizeHint().width() + WIDTH_RESERVE_PX <= scroller.viewport().width()


@pytest.mark.parametrize("page", ADMIN_PAGES)
def test_admin_pages_fit_the_width(machine, page):
    open_admin_overview(machine)
    assert fits_the_width(machine.view)
    machine.tap(page)
    machine.qtbot.wait(10)
    assert fits_the_width(machine.view)
