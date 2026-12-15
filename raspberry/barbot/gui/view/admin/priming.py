from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.config import PORT_COUNT
from barbot.logic.core.states import PRIMING_ML
from .base import AdminView
from .overview_tiles import tile

ALL = "Alle belegten füllen"
ARRIVED = "✓ angekommen"
NOTHING = "✕ nichts angekommen"
NOT_YET = "tippen"


class Priming(AdminView):
    """Pumpen füllen (B-060): after connecting the bottles, each pump draws PRIMING_ML into
    a glass, so the tubes are filled; the balance shows where nothing arrived."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._show_admin_page("Pumpen füllen")
        hint = QtWidgets.QLabel(f"Glas auf die Plattform stellen. Jede Pumpe gibt {PRIMING_ML} ml ab, "
                                "die Waage prüft, ob etwas angekommen ist.")
        hint.setProperty("class", "Hint")
        self._content.layout().addWidget(hint)
        self._ports = [port for port in range(PORT_COUNT)
                       if self.barbot_.ports.ingredient_at_port(port) is not None]
        self._all_button = self._add_button(ALL, lambda: self._prime(self._ports), "PrimaryButton")
        self._all_button.setEnabled(bool(self._ports))
        self._add_pumps()
        self._add_dummy_widget_to_content()
        # results only for this visit: the screen comes back after the bot primed
        self._shown_results = False

    def _add_pumps(self):
        grid = QtWidgets.QWidget()
        grid.setLayout(QtWidgets.QGridLayout())
        grid.layout().setContentsMargins(0, 0, 0, 0)
        self._content.layout().addWidget(grid)
        self.pumps = {}
        for port in range(PORT_COUNT):
            ingredient = self.barbot_.ports.ingredient_at_port(port)
            name = ingredient.name if ingredient is not None else "leer"
            button = tile(f"{port + 1} {name}", NOT_YET if ingredient is not None else "", "PumpTile")
            button.setEnabled(ingredient is not None)
            button.clicked.connect(lambda _, p=port: self._prime([p]))
            self.pumps[port] = button
            grid.layout().addWidget(button, port // 2, port % 2)

    def _prime(self, ports):
        self._shown_results = True
        self.barbot_.start_priming(ports)

    def result_text(self, port: int) -> str:
        """What the screen shows below a port"""
        return self.pumps[port].subtitle.text()

    def showEvent(self, event: QtCore.QEvent):  # pylint: disable=invalid-name
        """Back from priming: show what arrived"""
        super().showEvent(event)
        if not self._shown_results:
            return
        for port, arrived in self.barbot_.priming_results.items():
            label = self.pumps[port].subtitle
            label.setText(ARRIVED if arrived else NOTHING)
            label.setProperty("state", "ok" if arrived else "missing")
            label.style().unpolish(label)
            label.style().polish(label)
