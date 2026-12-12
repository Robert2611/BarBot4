from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from ..user import UserView

ADMIN_TITLE = "Admin"
BACK_TO_OVERVIEW = "‹ " + ADMIN_TITLE


class AdminView(UserView):
    """Base class for the admin views"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._content.setLayout(QtWidgets.QVBoxLayout())
        self._fixed_content.setLayout(QtWidgets.QVBoxLayout())

    def _add_breadcrumb_to_fixed_content(self, title_name: str):
        """Show where the page is in the admin area, '‹ Admin / <title>',
        where '‹ Admin' goes back to the overview"""
        from .overview import Overview
        breadcrumb = QtWidgets.QWidget()
        breadcrumb.setProperty("class", "Breadcrumb")
        breadcrumb.setLayout(QtWidgets.QHBoxLayout())
        breadcrumb.layout().setContentsMargins(0, 0, 0, 0)

        back_button = QtWidgets.QPushButton(BACK_TO_OVERVIEW)
        back_button.setProperty("class", "BreadcrumbBack")
        back_button.setSizePolicy(QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Preferred)
        def btn_click():
            return self.switch_view_trigger.emit(Overview(self.barbot_, self.recipes))
        back_button.clicked.connect(btn_click)
        breadcrumb.layout().addWidget(back_button)

        separator = QtWidgets.QLabel("/")
        separator.setProperty("class", "Headline")
        separator.setSizePolicy(QtWidgets.QSizePolicy.Maximum, QtWidgets.QSizePolicy.Preferred)
        breadcrumb.layout().addWidget(separator)

        title = QtWidgets.QLabel(title_name)
        title.setProperty("class", "Headline")
        breadcrumb.layout().addWidget(title, 1)

        self._fixed_content.layout().addWidget(breadcrumb)
