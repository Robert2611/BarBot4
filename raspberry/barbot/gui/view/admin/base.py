from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from ...common import engrave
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

    def _show_admin_page(self, title_name: str):
        """Show '‹ Admin / <title>' in the admin bar, where '‹ Admin' goes back
        to the overview"""
        from .overview import Overview
        layout = self._admin_location.layout()
        while layout.count():
            _remove(layout.takeAt(0).widget())

        back_button = QtWidgets.QPushButton(BACK_TO_OVERVIEW)
        def back():
            return self.switch_view_trigger.emit(Overview(self.barbot_, self.recipes))
        back_button.clicked.connect(back)
        self.__add_to_location(back_button, "NavButton")
        self.__add_to_location(QtWidgets.QLabel("/"), "AdminBarSeparator")
        self.__add_to_location(QtWidgets.QLabel(title_name), "AdminBarTitle", 1)

    def admin_location(self) -> list:
        """The texts the admin bar shows for where the page is, in order"""
        layout = self._admin_location.layout()
        return [layout.itemAt(i).widget().text() for i in range(layout.count())]
