"""The real BarBot and MainWindow on the scriptable fake mainboard, for GUI tests
(dialog table B-020, user flows B-021), and a simulated user who taps the screen.

The state machine's own waits run in simulated time (FastTime), and every data
folder (recipes, orders, config.yaml, ports.yaml) is a temporary one.
"""
import threading
import time as real_time
from pathlib import Path
from typing import List, Optional

from PyQt5 import QtCore, QtGui, QtWidgets, sip

from barbot.gui.main_window import MainWindow
from barbot.gui.view.general import BusyView
from barbot.logic import BarBot, Mainboard
from barbot.logic.communication import BoardType
from barbot.logic.communication.connection.mockup import InstantClock, MainboardConnectionMockup
from barbot.logic.config import BarBotConfig, PortConfiguration, barbot_config, get_ingredient_by_identifier
from barbot.logic.config import port_config
from barbot.logic.core import states
from barbot.logic.recipes import party, recipe_collection
from barbot.logic.recipes.recipe_collection import RecipeCollection

GIN = get_ingredient_by_identifier("gin")
ALL_BOARDS = list(BoardType)
WAIT_MS = 10000


# the signals MainWindow.set_view connects for the screen it shows
VIEW_SIGNALS = ("switch_view_trigger", "show_message_trigger", "open_input_method_trigger",
                "close_keyboard_trigger")


class WindowCheck(QtCore.QObject):
    """Checks what the Pi can't stand (B-062), each time the window gets a screen or a
    control: a second window (on Wayland a window can't place itself and goes behind
    the main window when that is tapped) and a screen signal connected twice (each
    message came once more every time the screen was shown again)."""

    def __init__(self, window: MainWindow):
        super().__init__()
        self.window = window
        self.problems: List[str] = []
        self._active = True
        # windows left over from earlier tests are theirs
        self._earlier = set(QtWidgets.QApplication.topLevelWidgets())
        window.installEventFilter(self)
        window._content_wrapper.installEventFilter(self)

    def eventFilter(self, watched, event) -> bool:  # pylint: disable=invalid-name
        """A screen or control was added: check once the event loop has shown it"""
        if event.type() == QtCore.QEvent.ChildAdded:
            QtCore.QTimer.singleShot(0, self.check)
        return False

    def stop(self):
        """No more checks: a check still queued would find the window being torn down"""
        self._active = False
        if not sip.isdeleted(self.window):
            self.window.removeEventFilter(self)
            self.window._content_wrapper.removeEventFilter(self)

    def check(self):
        """Record what is wrong now"""
        if not self._active or sip.isdeleted(self.window):
            return
        for widget in QtWidgets.QApplication.topLevelWidgets():
            if widget is not self.window and widget not in self._earlier and widget.isVisible():
                problem = f"a window of its own: {type(widget).__name__} {_text_of(widget)!r}"
                if problem not in self.problems:
                    self.problems.append(problem)
        view = self.window._current_view
        if view is None or sip.isdeleted(view):
            return
        for name in VIEW_SIGNALS:
            count = view.receivers(getattr(view, name))
            if count > 1:
                problem = f"{type(view).__name__}.{name} connected {count} times"
                if problem not in self.problems:
                    self.problems.append(problem)

    def assert_fine(self):
        """Fail with everything recorded"""
        self.check()
        assert not self.problems, "; ".join(self.problems)


def _text_of(widget) -> str:
    return widget.text() if isinstance(widget, (QtWidgets.QLabel, QtWidgets.QPushButton)) else ""


class FastTime:
    """Stands in for the time module in states.py: waits pass in simulated
    time, with a token real pause so the bot thread doesn't spin"""

    def __init__(self):
        self._now = 0.0

    def time(self) -> float:
        return self._now

    def sleep(self, seconds: float):
        self._now += max(0.0, seconds)
        real_time.sleep(0.001)


def use_temporary_data(monkeypatch, folder: Path) -> dict:
    """Point every data folder of the app at subfolders of `folder`"""
    folders = {name: folder / name for name in ("recipes", "set", "old", "orders", "data")}
    for path in folders.values():
        path.mkdir(exist_ok=True)
    monkeypatch.setattr(states, "time", FastTime())
    monkeypatch.setattr(party, "orders_directory", str(folders["orders"]))
    monkeypatch.setattr(recipe_collection, "recipes_directory", str(folders["recipes"]))
    monkeypatch.setattr(recipe_collection, "old_recipes_directory", str(folders["old"]))
    monkeypatch.setattr(barbot_config, "data_directory", str(folders["data"]))
    monkeypatch.setattr(port_config, "data_directory", str(folders["data"]))
    return folders


class Machine:
    """BarBot + MainWindow on the scriptable fake mainboard"""

    def __init__(self, qtbot, boards: List[BoardType] = None, recipes: RecipeCollection = None):
        boards = ALL_BOARDS if boards is None else boards
        self.qtbot = qtbot
        self.fake = MainboardConnectionMockup(clock=InstantClock())
        self.fake.set_result_for_getter("GetFirmwareVersion", 999999)
        self.fake.set_result_for_getter("IsIdle", 1)
        self.fake.set_result_for_getter("HasGlas", 1)
        self.fake.set_result_for_getter("GetConnectedBoards", sum(1 << b.value for b in boards))
        self.config = BarBotConfig(load_on_init=False)
        self.config.mac_address = "00:00:00:00:00:00"
        self.config.stirrer_connected = True
        self.config.ice_crusher_connected = True
        self.config.straw_dispenser_connected = True
        self.config.sugar_dispenser_connected = True
        self.ports = PortConfiguration(load_on_init=False)
        self.ports.update({0: GIN})
        self.bot = BarBot(self.config, self.ports, Mainboard(self.fake))
        self.recipes = recipes if recipes is not None else RecipeCollection()
        self.window = MainWindow(self.bot, self.recipes)
        qtbot.addWidget(self.window)
        self.window_check = WindowCheck(self.window)
        # what the busy view showed for each message: (message, texts, buttons)
        self.screens = []
        self.window._message_trigger.connect(self._record_screen)
        # short notes shown on top ("Rezept gespeichert", ...)
        self.splashes: List[str] = []
        self.window.splash_shown.connect(self.splashes.append)
        self.thread = threading.Thread(target=self.bot.run, daemon=True)

    def _record_screen(self, message):
        texts, buttons = shown(self.window)
        self.screens.append((message, texts, buttons))

    # --- running ---------------------------------------------------------------

    def start(self, wait_idle=True):
        self.thread.start()
        if wait_idle:
            self.wait_idle()
        self.fake.sent_lines.clear()

    def wait_idle(self):
        # and shown: a screen that comes back is shown by a queued event, after which
        # its showEvent updates it (the results of Pumpen füllen)
        self.qtbot.waitUntil(
            lambda: not self.bot.is_busy and not isinstance(self.window._current_view, BusyView)
            and (not self.window.isVisible() or self.window._current_view.isVisible()),
            timeout=WAIT_MS)

    def wait_until(self, condition):
        self.qtbot.waitUntil(lambda: bool(condition()), timeout=WAIT_MS)

    def wait_screen(self, message):
        """Wait until the screen showed this message, return (texts, buttons)"""
        self.wait_until(lambda: any(s[0] == message for s in self.screens))
        return next((texts, buttons) for m, texts, buttons in self.screens if m == message)

    def wait_splash(self, text):
        self.wait_until(lambda: text in self.splashes)

    def stop(self):
        self.bot.abort()
        self.bot.abort_mixing()  # releases a held command
        self.thread.join(5)
        # no second window, no screen connected twice (B-062)
        self.window_check.assert_fine()
        self.window_check.stop()
        # the fake refuses what the firmware would (B-032): the app never should
        assert not self.fake.refused_lines, f"the mainboard refused {self.fake.refused_lines}"
        # nothing to record once stopped: messages the bot sent while stopping arrive later
        self.window._message_trigger.disconnect(self._record_screen)
        self.window.splash_shown.disconnect(self.splashes.append)
        # delete the screens the window let go of (deleteLater), as the app's event loop does
        # right away. Left pending after the test, they were freed later by the garbage
        # collector in pieces, which segfaulted Qt in an unrelated test (B-047).
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)

    # --- what the screen shows -------------------------------------------------

    @property
    def view(self):
        return self.window._current_view

    def sent(self, command):
        return [line for line in self.fake.sent_lines if line.split()[0] == command]

    @property
    def orders(self):
        return len(self.bot.parties.current_party.orders)

    # --- the user --------------------------------------------------------------

    def buttons(self, text: Optional[str] = None, root: QtWidgets.QWidget = None):
        """Visible buttons of the current view (or root) with this text"""
        root = root if root is not None else self.view
        return [b for b in root.findChildren(QtWidgets.QPushButton)
                if b.isVisibleTo(root) and (text is None or b.text() == text)]

    def tap(self, text: str, root: QtWidgets.QWidget = None):
        """Tap the visible button with this text"""
        found = self.buttons(text, root)
        names = [b.text() for b in self.buttons(root=root)]
        assert len(found) == 1, f"{len(found)} buttons {text!r} on the screen: {names}"
        found[0].click()
        self.window_check.assert_fine()

    def tap_next_to(self, title: str, button_class: Optional[str]):
        """Tap the icon button that belongs to the recipe with this title"""
        for button in self.buttons():
            if button.property("class") != button_class or (button_class is None and button.text()):
                continue
            box = button.parentWidget()
            for _ in range(3):
                if any(label.text() == title and label.property("class") == "RecipeTitle"
                       for label in box.findChildren(QtWidgets.QLabel)):
                    button.click()
                    return
                box = box.parentWidget()
        raise AssertionError(f"no {button_class} button for {title!r}")

    def open_admin(self):
        """Tap the header twice, as the admin does"""
        self.window.header_clicked(None)
        self.window.header_clicked(None)

    def type_text(self, line_edit: QtWidgets.QLineEdit, text: str, clear: bool = True):
        """Type on the on-screen keyboard that tapping the field opens,
        first deleting what is in the field (unless clear is False)"""
        tap_field(self.view, line_edit)
        keyboard = self.window._keyboard
        assert keyboard is not None, "no keyboard opened"
        self.window_check.assert_fine()
        while clear and line_edit.text():
            self.tap("←", keyboard)
        for char in text:
            if char.isupper():
                self.tap("▲", keyboard)
            self.tap(char, keyboard)
        self.window.close_keyboard()

    def choose(self, selector, item_text: str):
        """Tap a selector and pick an item in the list that opens"""
        selector.click()
        self.tap(item_text, self.window._keyboard)

    def enter_number(self, spin_box: QtWidgets.QSpinBox, digits: str):
        """Enter a number on the numpad that opens when the finger is on the field"""
        QtWidgets.QApplication.sendEvent(spin_box, QtCore.QEvent(QtCore.QEvent.Enter))
        numpad = self.window._keyboard
        assert numpad is not None, "no numpad opened"
        for digit in digits:
            self.tap(digit, numpad)
        self.tap("Ok", numpad)


def tap_field(view: QtWidgets.QWidget, field: QtWidgets.QWidget):
    """Tap a text field: give the press to the screen's event filter, which sees it before the
    field does. Sent through Qt, a press on a field of the hidden test window never arrives."""
    press = QtGui.QMouseEvent(QtCore.QEvent.MouseButtonPress, QtCore.QPointF(2, 2), QtCore.Qt.LeftButton,
                              QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    assert view.eventFilter(field, press), "the screen ignored the tap"


def visible_buttons(window) -> List[QtWidgets.QPushButton]:
    view = window._current_view
    if not isinstance(view, BusyView):
        return []
    container = view._message_container if view._message_container.isVisibleTo(view) \
        else view._content_container
    return [b for b in container.findChildren(QtWidgets.QPushButton) if b.isVisibleTo(view)]


def shown(window):
    """(texts, buttons) of the busy view: the message if one is shown, else its content"""
    view = window._current_view
    if not isinstance(view, BusyView):
        return [], []
    root = view._message if view._message_container.isVisibleTo(view) else view
    texts = [label.text() for label in root.findChildren(QtWidgets.QLabel)
             if label.text() and label.isVisibleTo(view)]
    return texts, [b.text() for b in visible_buttons(window)]
