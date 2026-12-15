from typing import List
from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.communication import BoardType
from barbot.logic.config.barbot_config import STIRRING_TIME_MIN
from .base import AdminView
from .boards import BOARDS, STATE_TEXTS, Board, BoardState, board_icon, board_state
from .updates import firmware_version_text

# the values of each board, on Einstellungen before B-060
BOARD_SETTINGS = {
    # Mix has no maximum; 10 s is this screen's own limit
    BoardType.MIXER: [{"name": "Dauer Rühren [ms]", "setting": "stirring_time",
                       "type": int, "min": STIRRING_TIME_MIN, "max": 10000, "step": 1000}],
    BoardType.CRUSHER: [{"name": "Eis Menge [g]", "setting": "ice_amount",
                         "type": int, "min": 1, "max": 300}],
    BoardType.SUGAR: [{"name": "Zucker g/Tl", "setting": "sugar_per_unit",
                       "type": int, "min": 1, "max": 10}],
}

CALIBRATE = "Kalibrieren"


class Modules(AdminView):
    """Module (B-060): the mainboard and a card per extension board, with whether the
    mainboard found it, the switch that says it is fitted, and its values. The balance
    card has the weight and the calibration."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)
        self._entries: List[dict] = []
        self.states = {}

        self._show_admin_page("Module")
        hint = QtWidgets.QLabel("Häkchen: Modul ist eingebaut und wird verwendet.")
        hint.setProperty("class", "Hint")
        self._content.layout().addWidget(hint)
        self._add_mainboard_card()
        for board in BOARDS:
            self._add_board_card(board)
        self._add_button("Speichern", self._save, "PrimaryButton")
        self._add_dummy_widget_to_content()

    def _card(self, icon: str, name: str, state: BoardState, state_text: str) -> QtWidgets.QWidget:
        card = QtWidgets.QWidget()
        card.setProperty("class", "BoardCard")
        card.setLayout(QtWidgets.QVBoxLayout())
        top = QtWidgets.QWidget()
        top.setLayout(QtWidgets.QHBoxLayout())
        top.layout().setContentsMargins(0, 0, 0, 0)
        top.layout().addWidget(board_icon(icon, 26, state))
        title = QtWidgets.QLabel(name)
        title.setProperty("class", "BoardName")
        top.layout().addWidget(title, 1)
        state_label = QtWidgets.QLabel(state_text)
        state_label.setProperty("class", "BoardState")
        state_label.setProperty("state", state.value)
        top.layout().addWidget(state_label)
        card.layout().addWidget(top)
        card.top = top
        self._content.layout().addWidget(card)
        return card

    def _add_mainboard_card(self):
        version = firmware_version_text(self.barbot_.mainboard_firmware_version,
                                        self.barbot_.mainboard_firmware_commit)
        card = self._card("plug-on.png", "Mainboard", BoardState.READY, "Verbunden")
        card.layout().addWidget(QtWidgets.QLabel(f"Firmware {version}"))

    def _add_board_card(self, board: Board):
        state = board_state(self.barbot_, board)
        self.states[board.type] = state
        detected = board.type in self.barbot_.connected_boards
        text = STATE_TEXTS[state]
        if state == BoardState.UNUSED and detected:
            text = "Erkannt, aus"
        card = self._card(board.icon, board.name, state, text)
        if board.setting is not None:
            entry = {"name": board.name, "setting": board.setting, "type": bool}
            self._entries.append(entry)
            card.top.layout().addWidget(self._setting_widget(entry))
        if state == BoardState.MISSING:
            warning = QtWidgets.QLabel("Eingeschaltet, aber nicht erkannt.")
            warning.setProperty("class", "HasError")
            card.layout().addWidget(warning)
        if board.type == BoardType.BALANCE:
            self._add_balance(card)
        for entry in BOARD_SETTINGS.get(board.type, []):
            entry = dict(entry)
            self._entries.append(entry)
            card.layout().addWidget(self._setting_row(entry))

    def _add_balance(self, card: QtWidgets.QWidget):
        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QHBoxLayout())
        row.layout().setContentsMargins(0, 0, 0, 0)
        self._weight_label = QtWidgets.QLabel("Gewicht: - g")
        row.layout().addWidget(self._weight_label, 1)
        calibrate = QtWidgets.QPushButton(CALIBRATE)
        calibrate.clicked.connect(self._calibrate)
        row.layout().addWidget(calibrate)
        card.layout().addWidget(row)
        self.get_weight(self._set_weight)

    def _set_weight(self, weight):
        try:
            self._weight_label.setText(f"Gewicht: {weight:.0f} g" if weight is not None else "Gewicht: - g")
        except RuntimeError:
            # the screen was closed in the meantime
            pass

    def _calibrate(self):
        from .balance_calibration import BalanceCalibration
        self._open(BalanceCalibration)

    def setting_widget(self, setting: str) -> QtWidgets.QWidget:
        """The input of a config field, e.g. 'ice_amount'"""
        return next(entry["widget"] for entry in self._entries if entry["setting"] == setting)

    def _save(self):
        self._store_settings(self._entries)
        # the bot checks the fitted boards when it connects
        self.barbot_.reconnect()
        self.show_message_trigger.emit(
            "Module wurden gespeichert, barbot wird neu gestartet")
