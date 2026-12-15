from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.config.barbot_config import CLEANING_TIME_MAX, CLEANING_TIME_MIN
from .base import AdminView
from ...common import section_title

# the cleaning time lives here since B-059 (on Einstellungen before)
CLEANING_SETTINGS = [
    {"name": "Dauer je Pumpe [ms]", "setting": "cleaning_time",
     "type": int, "min": CLEANING_TIME_MIN, "max": CLEANING_TIME_MAX},
]


class Cleaning(AdminView):
    """Reinigen: flush the pumps with water, half the machine or one pump at a time,
    as a glass under them catches the water"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._entries = [dict(entry) for entry in CLEANING_SETTINGS]

        self._show_admin_page("Reinigen")
        self._add_button("Reinigen linke Hälfte", self._clean_left)
        self._add_button("Reinigen rechte Hälfte", self._clean_right)
        self._add_button_grid_for_single_ports()
        self._content.layout().addWidget(section_title("Einstellung"))
        for entry in self._entries:
            self._content.layout().addWidget(self._setting_row(entry))
        self._add_button("Speichern", self._save, "PrimaryButton")

        self._add_dummy_widget_to_content()

    def _add_button_grid_for_single_ports(self):
        grid = QtWidgets.QWidget()
        grid.setLayout(QtWidgets.QGridLayout())
        self._content.layout().addWidget(grid)
        for column in range(6):
            for row in range(2):
                port = row * 6 + column
                button = QtWidgets.QPushButton(str(port + 1))
                button.clicked.connect(
                    lambda _, pid=port: self._clean_single(pid))
                grid.layout().addWidget(button, row, column)

    def _clean_left(self):
        self.barbot_.start_cleaning_cycle(range(0, 6))

    def _clean_right(self):
        self.barbot_.start_cleaning_cycle(range(6, 12))

    def _clean_single(self, port):
        self.barbot_.start_cleaning(port)

    def _save(self):
        # read when cleaning, so no reconnect is needed
        self._store_settings(self._entries)
        self.show_message_trigger.emit("Reinigung wurde gespeichert")
