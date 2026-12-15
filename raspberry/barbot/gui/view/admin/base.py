from typing import List, Optional, Type
from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot
from ...common import InputMethod, engrave
from ..user import UserView

ADMIN_TITLE = "Admin"
BACK_TO_OVERVIEW = "‹ " + ADMIN_TITLE
LEAVE_ADMIN = "Beenden ✕"


def _remove(widget: QtWidgets.QWidget):
    """Take a widget off the screen at once and free it"""
    widget.setParent(None)
    widget.deleteLater()


class AdminView(UserView):
    """Base class for the admin views. Instead of the user navigation the header
    shows the admin bar: where the page is ('ADMIN' or '‹ Admin / <page>') and
    a button that leaves the admin area."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._content.setLayout(QtWidgets.QVBoxLayout())
        self._fixed_content.setLayout(QtWidgets.QVBoxLayout())
        self.__replace_navigation_with_admin_bar()

    def __replace_navigation_with_admin_bar(self):
        layout = self.navigation.layout()
        while layout.count():
            _remove(layout.takeAt(0).widget())
        self._navigation_buttons = {}

        self._admin_location = QtWidgets.QWidget()
        self._admin_location.setLayout(QtWidgets.QHBoxLayout())
        self._admin_location.layout().setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._admin_location, 1)
        self.__add_to_location(QtWidgets.QLabel(ADMIN_TITLE), "AdminBarTitle")

        leave_button = QtWidgets.QPushButton(LEAVE_ADMIN)
        leave_button.setProperty("class", "NavButton")
        engrave(leave_button)
        def leave():
            from ..user import ListRecipes
            return self.switch_view_trigger.emit(ListRecipes(self.barbot_, self.recipes))
        leave_button.clicked.connect(leave)
        layout.addWidget(leave_button)

    def __add_to_location(self, widget: QtWidgets.QWidget, css_class: str, stretch: int = 0):
        widget.setProperty("class", css_class)
        engrave(widget)
        self._admin_location.layout().addWidget(widget, stretch)

    def _show_admin_page(self, title_name: str, back_to: Optional[Type["AdminView"]] = None,
                         back_name: str = ADMIN_TITLE):
        """Show '‹ Admin / <title>' in the admin bar, where '‹ Admin' goes back
        to the overview, or '‹ <back_name> / <title>' going back to the page back_to"""
        if back_to is None:
            from .overview import Overview
            back_to = Overview
        layout = self._admin_location.layout()
        while layout.count():
            _remove(layout.takeAt(0).widget())

        back_button = QtWidgets.QPushButton("‹ " + back_name)
        def back():
            return self.switch_view_trigger.emit(back_to(self.barbot_, self.recipes))
        back_button.clicked.connect(back)
        self.__add_to_location(back_button, "NavButton")
        self.__add_to_location(QtWidgets.QLabel("/"), "AdminBarSeparator")
        self.__add_to_location(QtWidgets.QLabel(title_name), "AdminBarTitle", 1)

    def admin_location(self) -> list:
        """The texts the admin bar shows for where the page is, in order"""
        layout = self._admin_location.layout()
        return [layout.itemAt(i).widget().text() for i in range(layout.count())]

    def _open(self, view_class: Type["AdminView"]):
        """Show another admin page"""
        self.switch_view_trigger.emit(view_class(self.barbot_, self.recipes))

    # --- settings: a field per config value (Module, Maschine, Reinigen) ----------

    def _setting_widget(self, entry: dict) -> QtWidgets.QWidget:
        """The input for one config setting: {"setting": field, "type": int or bool,
        "min", "max", "step"}. The entry keeps it, _store_settings() writes it back."""
        value = getattr(self.barbot_.config, entry["setting"])
        if entry["type"] == bool:
            widget = QtWidgets.QCheckBox()
            widget.setChecked(value)
        else:
            widget = QtWidgets.QSpinBox()
            widget.setMinimum(entry.get("min", 0))
            widget.setMaximum(entry.get("max", 99999))
            widget.setSingleStep(entry.get("step", 1))
            widget.setValue(value)
            # an event filter, not a replaced enterEvent holding self: that would be a
            # reference cycle that keeps the screen alive after closing (B-047)
            widget.installEventFilter(self)
        entry["widget"] = widget
        return widget

    def _setting_row(self, entry: dict) -> QtWidgets.QWidget:
        """The name of a setting and its input side by side"""
        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QHBoxLayout())
        row.layout().setContentsMargins(0, 0, 0, 0)
        row.layout().addWidget(QtWidgets.QLabel(entry["name"]), 1)
        row.layout().addWidget(self._setting_widget(entry))
        return row

    def _store_settings(self, entries: List[dict]):
        """Write the inputs of these entries to the config and save it"""
        config = self.barbot_.config
        for entry in entries:
            widget = entry["widget"]
            value = widget.isChecked() if entry["type"] == bool else widget.value()
            setattr(config, entry["setting"], value)
        config.save()

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:  # pylint: disable=invalid-name
        """Open the numpad when the finger enters a number field"""
        if event.type() == QtCore.QEvent.Enter and isinstance(watched, QtWidgets.QSpinBox):
            self.open_input_method_trigger.emit(watched, InputMethod.NUMPAD)
        return super().eventFilter(watched, event)

    def _add_button(self, text: str, slot, css_class: Optional[str] = None) -> QtWidgets.QPushButton:
        """A button at the end of the content"""
        button = QtWidgets.QPushButton(text)
        if css_class:
            button.setProperty("class", css_class)
        button.clicked.connect(slot)
        self._content.layout().addWidget(button)
        return button
