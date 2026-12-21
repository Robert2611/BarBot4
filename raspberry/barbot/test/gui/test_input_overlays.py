"""The keyboard, numpad and list selector are children of the main window, not windows of
their own: on the Pi (Wayland) a window can't place itself, so the keyboard showed in the
middle of the screen, and tapping the next field put the main window over it, while taps
still typed into a field nobody could see."""
import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

from barbot.gui.controls import Keyboard, ListSelector, Numpad
from barbot.gui.view.user import ListRecipes, RecipeNewOrEdit

from .machine import Machine, tap_field, use_temporary_data


@pytest.fixture(name="machine")
def fixture_machine(qtbot, monkeypatch, tmp_path):
    use_temporary_data(monkeypatch, tmp_path)
    machine = Machine(qtbot)
    machine.start()
    yield machine
    machine.stop()


def open_new_recipe(machine) -> RecipeNewOrEdit:
    machine.tap("Neu")
    assert isinstance(machine.view, RecipeNewOrEdit)
    return machine.view


def assert_at_bottom_of_window(machine, control):
    assert control.parentWidget() is machine.window
    assert control.isVisibleTo(machine.window)
    window = machine.window.rect()
    assert control.geometry().bottom() == window.bottom()
    assert control.geometry().left() == window.left()
    assert control.geometry().width() == window.width()
    # above the screen, which the window created before it
    assert machine.window.children()[-1] is control


def press_window(machine, pos: QtCore.QPoint):
    press = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, QtCore.QPointF(pos), QtCore.Qt.LeftButton,
                              QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    machine.window.mousePressEvent(press)


def test_the_keyboard_is_at_the_bottom_of_the_window(machine):
    view = open_new_recipe(machine)
    tap_field(view, view._name_widget)
    keyboard = machine.window._keyboard
    assert isinstance(keyboard, Keyboard)
    assert_at_bottom_of_window(machine, keyboard)


def test_tapping_the_next_field_types_there(machine):
    view = open_new_recipe(machine)
    machine.type_text(view._name_widget, "Ab")
    tap_field(view, view._pre_instruction_widget)
    keyboard = machine.window._keyboard
    assert keyboard.target is view._pre_instruction_widget
    assert_at_bottom_of_window(machine, keyboard)
    machine.tap("x", keyboard)
    assert view._pre_instruction_widget.text() == "x"
    assert view._name_widget.text() == "Ab"
    # the keyboard of the name is gone, not hidden behind the screen
    QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert machine.window.findChildren(Keyboard) == [keyboard]


def test_a_tap_between_the_keys_keeps_the_keyboard(machine, monkeypatch):
    view = open_new_recipe(machine)
    tap_field(view, view._name_widget)
    keyboard = machine.window._keyboard
    monkeypatch.setattr(machine.window, "_keyboard_open_time", 0)
    press_window(machine, keyboard.geometry().center())
    assert machine.window._keyboard is keyboard


def test_a_tap_above_the_keyboard_closes_it(machine, monkeypatch):
    view = open_new_recipe(machine)
    tap_field(view, view._name_widget)
    monkeypatch.setattr(machine.window, "_keyboard_open_time", 0)
    press_window(machine, QtCore.QPoint(10, 10))
    assert machine.window._keyboard is None


def test_leaving_the_screen_closes_the_keyboard(machine):
    view = open_new_recipe(machine)
    tap_field(view, view._name_widget)
    machine.tap("Liste")
    assert isinstance(machine.view, ListRecipes)
    assert machine.window._keyboard is None


def test_the_numpad_is_at_the_bottom_of_the_window(machine):
    spin_box = QtWidgets.QSpinBox(machine.view)
    machine.window.open_numpad(spin_box)
    numpad = machine.window._keyboard
    assert isinstance(numpad, Numpad)
    assert_at_bottom_of_window(machine, numpad)


def test_the_list_selector_covers_the_window(machine):
    view = open_new_recipe(machine)
    ingredient, _ = view._ingredient_widgets[0]
    ingredient.click()
    selector = machine.window._keyboard
    assert isinstance(selector, ListSelector)
    assert selector.parentWidget() is machine.window
    assert selector.isVisibleTo(machine.window)
    assert selector.geometry() == machine.window.rect()


def test_a_message_is_shown_once_after_every_action(machine):
    """The Nachschlag screen comes back after each action: its messages arrived once
    more each time, because set_view connected its signals again"""
    from barbot.gui.view.user import SingleIngredient
    from .machine import GIN
    machine.tap("Nachschlag")
    for _ in range(3):
        assert isinstance(machine.view, SingleIngredient)
        machine.splashes.clear()
        machine.choose(machine.view._ingredient_widget, GIN.name)
        machine.choose(machine.view._amount_widget, "2")
        machine.tap("Los")
        machine.wait_until(lambda: machine.sent("Draft"))
        machine.wait_idle()
        machine.fake.sent_lines.clear()
        assert machine.splashes == ["Zutat wird hinzugefügt"]


def test_the_splash_is_in_the_middle_of_the_window(machine):
    machine.window._show_message_splash("Hallo")
    splash = machine.window.children()[-1]
    assert splash.text() == "Hallo"
    assert splash.isVisibleTo(machine.window)
    assert splash.geometry().center() == machine.window.rect().center()


@pytest.mark.parametrize("make", [lambda: Keyboard(QtWidgets.QLineEdit()),
                                  lambda: Numpad(QtWidgets.QSpinBox())], ids=["keyboard", "numpad"])
def test_a_press_between_the_keys_stays_in_the_control(qtbot, make):
    control = make()
    qtbot.addWidget(control)
    press = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, QtCore.QPointF(1, 1), QtCore.Qt.LeftButton,
                              QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    press.ignore()
    control.mousePressEvent(press)
    assert press.isAccepted()
