from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from .base import AdminView
from ..base import View


class System(AdminView):
    """Restart or close the app, restart or shut down the Pi"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)
        self._show_admin_page("System")
        system = QtWidgets.QWidget()
        self._content.layout().addWidget(system, 1)
        View.set_system_view(system, self.barbot_)
