import os
import logging
import time
from PyQt5 import QtWidgets, Qt, QtCore
from barbot.logic import BarBot, UserMessageType, UserNoticeType, BarBotStateEnum
from barbot.logic.recipes import RecipeCollection
from .common import is_raspberry, css_path, load_fonts, set_no_spacing, InputMethod
from .controls import Keyboard, Numpad, ListSelector, SelectorButton

SPLASH_MESSAGE_DURATION_IN_SECONDS = 1.5
# a note from the bot stays a little longer: nobody tapped anything to expect it
NOTICE_DURATION_IN_SECONDS = 4

class MainWindow(QtWidgets.QMainWindow):
    """Main window for the barbot"""

    # https://stackoverflow.com/questions/2970312/pyqt4-qtcore-pyqtsignal-object-has-no-attribute-connect
    _barbot_state_trigger = QtCore.pyqtSignal(BarBotStateEnum)
    _mixing_progress_trigger = QtCore.pyqtSignal(int)
    _message_trigger = QtCore.pyqtSignal(UserMessageType)
    _show_message_trigger = QtCore.pyqtSignal(str)
    _notice_trigger = QtCore.pyqtSignal(UserNoticeType)
    # every splash shown, with its text (for tests)
    splash_shown = QtCore.pyqtSignal(str)
    def __init__(self, barbot_: BarBot, recipes: RecipeCollection):
        super().__init__()
        self._barbot = barbot_
        self._recipes = recipes
        self._keyboard_open_time = 0

        from .view.base import View # Local import to avoid circular dependency
        
        self._current_view = None
        self._last_idle_view = None
        self._keyboard: Keyboard = None
        self._timer: QtCore.QTimer
        self._admin_button_active: bool = False

        self.center = QtWidgets.QWidget()
        self.setCentralWidget(self.center)

        self.setProperty("class", "MainWindow")
        load_fonts()
        with open(os.path.join(css_path(), "main.qss"), encoding="utf-8") as file:
            self.styles = file.read()
        # replace the #iconpath# wildcard
        self.styles = self.styles.replace("#iconpath#", css_path().replace("\\", "/"))
        self.setStyleSheet(self.styles)

        def _handle_mouse_press(event):
            # If a keyboard/selector was opened very recently, ignore the event.
            # This prevents the initial touch "release" or "jitter" from closing the widget.
            if time.time() - self._keyboard_open_time < 0.5:
                return

            if self._keyboard is not None and self._keyboard.isVisible():
                # the controls (Keyboard, Numpad, ListSelector) are children of this window
                if self._keyboard.geometry().contains(event.pos()):
                    return
            self.close_keyboard()
        self.mousePressEvent = _handle_mouse_press

        # forward status changed
        self._barbot_state_trigger.connect(self.update_view)
        self._barbot.on_state_changed = self._barbot_state_trigger.emit

        # forward message changed
        self._message_trigger.connect(self._busyview_update_message)
        self._barbot.on_message_changed = self._message_trigger.emit

        # forward mixing progress changed
        self._mixing_progress_trigger.connect(self._busyview_set_progress)
        self._barbot.on_mixing_progress_changed = self._mixing_progress_trigger.emit

        # notes from the bot, shown as a splash
        self._notice_trigger.connect(self._show_notice)
        self._barbot.on_notice = self._notice_trigger.emit

        # make sure the message splash is created from  thread
        self._show_message_trigger.connect(self._show_message_splash)

        # remove borders and title bar
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint)
        self.center.setLayout(QtWidgets.QVBoxLayout())
        set_no_spacing(self.center.layout())

        # header
        header = QtWidgets.QWidget()
        header.setLayout(QtWidgets.QGridLayout())
        header.setProperty("class", "BarBotHeader")
        header.mousePressEvent = self.header_clicked
        self.center.layout().addWidget(header, 0)

        # content
        self._content_wrapper = QtWidgets.QWidget()
        self._content_wrapper.setLayout(QtWidgets.QGridLayout())
        set_no_spacing(self._content_wrapper.layout())
        self.center.layout().addWidget(self._content_wrapper, 1)

        self.update_view()
        self.setFixedSize(480, 800)
        # show fullscreen on raspberry
        if is_raspberry():
            self.showFullScreen()
            self.setCursor(QtCore.Qt.BlankCursor)
        else:
            self.show()

    @property
    def barbot_(self) -> BarBot:
        """The barbot"""
        return self._barbot

    @property
    def recipes(self) -> RecipeCollection:
        """The recipe collection"""
        return self._recipes

    def _busyview_set_progress(self, progress):
        """forward progress if the current view is a busyview"""
        from .view.general import BusyView
        if self._current_view is not None and isinstance(self._current_view, BusyView):
            self._current_view.set_progress(progress)

    def _busyview_update_message(self, message):
        """forward progress if the current view is a busyview"""
        from .view.general import BusyView
        if self._current_view is not None and isinstance(self._current_view, BusyView):
            self._current_view.update_message(message)

    def header_clicked(self, _):
        """Handle the header click"""
        from .view.admin import AdminLogin
        from .view.general import SystemBusyView
        if not self._admin_button_active:
            self._admin_button_active = True
            # reset the admin button after one second
            self._timer = QtCore.QTimer(self)

            def _reset_admin_button():
                self._admin_button_active = False

            self._timer.singleShot(1000, _reset_admin_button)
            return
        if not self._barbot.is_busy:
            self.set_view(AdminLogin(self._barbot, self._recipes))
        else:
            self.set_view(SystemBusyView(self._barbot, self._recipes))

    def close_keyboard(self):
        """Close the keyboard if it is visible"""
        if self._keyboard is not None:
            self._keyboard.close()
            self._keyboard.deleteLater()
            self._keyboard = None

    def _show_input_method(self, control: QtWidgets.QWidget):
        """Show a control opened for a field above everything else in the window"""
        self._keyboard = control
        self._keyboard_open_time = time.time()
        control.show()
        control.raise_()

    def _open_input_method(self, target, method: InputMethod):
        if method == InputMethod.KEYBOARD:
            self.open_keyboard(target)
        elif method == InputMethod.NUMPAD:
            self.open_numpad(target)
        elif method == InputMethod.LIST:
            self.open_list_selector(target)

    def open_keyboard(self, target: QtWidgets.QLineEdit):
        """Open a keyboard for a given target widget
        :param target: The line edit that should be edited by the keyboard"""
        self.close_keyboard()
        self._show_input_method(Keyboard(target, self.styles, self))

    def open_numpad(self, target: QtWidgets.QSpinBox):
        """Open a numpad for a given target widget
        :param target: The spin box that should be edited by the keyboard"""
        self.close_keyboard()
        self._show_input_method(Numpad(target, self.styles, self))

    def open_list_selector(self, target: "SelectorButton"):
        """Open a list selector for a given target widget
        :param target: The selector button that should be edited by the keyboard"""
        self.close_keyboard()
        selector = ListSelector(target.get_items(), self.styles, self)
        selector.on_item_selected.connect(target.handle_selection)
        self._show_input_method(selector)

    def set_view(self, view):
        """Set the current view of the barbot to the given one.
        :param view: View to be shown"""
        logging.debug("Set view: '%s'", view.__class__.__name__)
        if self._current_view == view:
            logging.debug("View is allready set")
            return
        # a control left open would type into a field of the screen that goes
        self.close_keyboard()
        # remove existing item from window
        if self._current_view is not None:
            # an idle view comes back after the busy view: connected again each time,
            # its messages arrived once more after every action
            self._disconnect_view(self._current_view)
            # switch from idle to busy?
            if self._current_view.is_idle_view and not view.is_idle_view:
                # just remove it from the visuals
                self._current_view.setParent(None)
            else:
                # delete the view
                self._current_view.deleteLater()
        self._current_view = view

        # connect signals
        self._current_view.switch_view_trigger.connect(self.set_view)
        self._current_view.show_message_trigger.connect(self._show_message_trigger.emit)
        self._current_view.open_input_method_trigger.connect(self._open_input_method)
        self._current_view.close_keyboard_trigger.connect(self.close_keyboard)

        # save the last used idle view
        if view.is_idle_view:
            self._last_idle_view = view
        self._content_wrapper.layout().addWidget(self._current_view)

    def _disconnect_view(self, view):
        """Undo what set_view connected"""
        for signal, slot in ((view.switch_view_trigger, self.set_view),
                             (view.show_message_trigger, self._show_message_trigger.emit),
                             (view.open_input_method_trigger, self._open_input_method),
                             (view.close_keyboard_trigger, self.close_keyboard)):
            signal.disconnect(slot)

    def update_view(self):
        """Set the view to the busy view if the barbot is busy.
        Else load the last idle view. If none was set, load the recipe list"""
        from .view.user import ListRecipes, OrderRecipe
        from .view.general import BusyView
        if not self._barbot.is_busy:
            # load the default view
            if self._last_idle_view is None or isinstance(
                self._last_idle_view, OrderRecipe
            ):
                self.set_view(ListRecipes(self._barbot, self._recipes))
            elif self._last_idle_view != self._current_view:
                self.set_view(self._last_idle_view)
        else:
            self.set_view(BusyView(self._barbot, self._recipes))

    def _show_notice(self, notice: UserNoticeType):
        """Show a note from the bot that needs no answer"""
        texts = {
            UserNoticeType.FIRMWARE_UPDATE_DONE: f"Firmware {self._barbot.mainboard_firmware_version} installiert",
        }
        self._show_message_splash(texts[notice], NOTICE_DURATION_IN_SECONDS)

    def _show_message_splash(self, message, seconds: float = SPLASH_MESSAGE_DURATION_IN_SECONDS):
        """Show a spash sceen with a given message.
        :param message: The message
        :param seconds: how long it stays"""
        self.splash_shown.emit(message)
        # a child of the window, not a window of its own: on Wayland a window can't
        # place itself and may end up behind the main window (like the keyboard)
        splash = QtWidgets.QLabel(message, self)
        splash.setProperty("class", "Splash")
        splash.setStyleSheet(self.styles)
        # the stylesheet sets font, padding and max-width, which the size needs
        splash.ensurePolished()
        # one line if it fits, else wrapped at the widest the stylesheet allows
        # (as a child, a wrapping label would take only part of that)
        splash.setWordWrap(False)
        splash.adjustSize()
        if splash.width() >= splash.maximumWidth():
            splash.setWordWrap(True)
            splash.resize(splash.maximumWidth(), splash.heightForWidth(splash.maximumWidth()))
        splash.move(self.rect().center() - splash.rect().center())
        splash.show()
        splash.raise_()

        # remove it after some time: the timer belongs to the splash, so it goes
        # with it when the window is closed first
        timer = QtCore.QTimer(splash)
        timer.setSingleShot(True)
        timer.timeout.connect(splash.deleteLater)
        timer.start(int(1000 * seconds))
