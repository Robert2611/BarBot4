"""Closed screens and controls are freed at once, without the garbage collector (B-047).

A signal connected to a lambda or a nested function that uses `self` makes a
reference cycle between the widget and its connection. A closed widget in such
a cycle is only freed when the garbage collector runs, which can be on the bot
thread, and PyQt can segfault there (the admin Overview did, found in B-046).
So every screen and control is built, closed and dropped here with the garbage
collector switched off, and must be gone afterwards."""
# pylint: disable=missing-function-docstring
import gc
import weakref
from pathlib import Path

import pytest
from PyQt5 import QtCore, QtWidgets

from barbot.gui.controls.brightness import BrightnessControl
from barbot.gui.controls.keyboard import Keyboard
from barbot.gui.controls.list_selector import ListSelector, SelectorButton
from barbot.gui.controls.numpad import Numpad
from barbot.gui.view import admin, general, user
from barbot.logic.recipes.recipe import load_recipe_from_file

from .machine import Machine, use_temporary_data

STANDARD_RECIPES = Path(__file__).resolve().parents[3] / "recipe-collections" / "standard-set"

VIEWS = [
    admin.AdminLogin, admin.Overview, admin.Bottles, admin.Priming, admin.BalanceCalibration,
    admin.Cleaning, admin.Modules, admin.MachineSettings, admin.Lighting, admin.System, admin.Updates, admin.RemoveRecipe, admin.RecipeSets,
    general.SystemBusyView, general.BusyView,
    user.ListRecipes, user.RecipeNewOrEdit, user.SingleIngredient, user.Statistics,
]


@pytest.fixture(name="machine", scope="module")
def fixture_machine(qapp, tmp_path_factory):  # pylint: disable=unused-argument
    monkeypatch = pytest.MonkeyPatch()
    use_temporary_data(monkeypatch, tmp_path_factory.mktemp("data"))
    machine = Machine(QtBotLike())
    machine.start()
    yield machine
    machine.stop()
    monkeypatch.undo()


class QtBotLike:
    """Machine needs only these of qtbot; the real one is function scoped"""

    @staticmethod
    def addWidget(widget):  # pylint: disable=invalid-name
        widget.setAttribute(QtCore.Qt.WA_DeleteOnClose)

    @staticmethod
    def waitUntil(condition, timeout):  # pylint: disable=invalid-name
        deadline = QtCore.QDeadlineTimer(timeout)
        while not condition():
            assert not deadline.hasExpired(), "timed out"
            QtWidgets.QApplication.processEvents()
            QtCore.QThread.msleep(5)


def assert_freed(make, machine):
    """Build a widget with make(), close it, drop it: with the garbage collector off it must be gone"""
    gc.collect()
    gc.disable()
    try:
        widget = make()
        ref = weakref.ref(widget)
        name = type(widget).__name__
        widget.deleteLater()
        del widget
        # a screen may still be waiting for the bot (a weight it asked for): give it time
        deadline = QtCore.QDeadlineTimer(5000)
        while ref() is not None and not deadline.hasExpired():
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            QtWidgets.QApplication.processEvents()
            QtCore.QThread.msleep(5)
        alive = ref() is not None
    finally:
        gc.enable()
    assert not alive, f"{name} is still alive after closing: a reference cycle keeps it"
    assert machine.bot.is_busy is False


@pytest.mark.parametrize("view_class", VIEWS, ids=lambda c: c.__name__)
def test_screens_are_freed(machine, view_class):
    assert_freed(lambda: view_class(machine.bot, machine.recipes), machine)


def test_screens_of_a_recipe_are_freed(machine):
    recipe = load_recipe_from_file(str(STANDARD_RECIPES), "Caribbean Sin.yaml")
    assert recipe is not None
    assert_freed(lambda: user.OrderRecipe(machine.bot, machine.recipes, recipe), machine)
    assert_freed(lambda: user.RecipeNewOrEdit(machine.bot, machine.recipes, recipe), machine)


def test_controls_are_freed(machine):
    assert_freed(lambda: Keyboard(QtWidgets.QLineEdit()), machine)
    assert_freed(lambda: Numpad(QtWidgets.QSpinBox()), machine)
    assert_freed(lambda: ListSelector([("a", 1), ("b", 2)]), machine)
    assert_freed(lambda: SelectorButton("a", lambda: [("a", 1)]), machine)
    assert_freed(lambda: BrightnessControl(machine.bot.config), machine)
