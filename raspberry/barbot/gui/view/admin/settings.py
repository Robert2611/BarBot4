from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.config.barbot_config import (
    CLEANING_TIME_MAX, CLEANING_TIME_MIN, PUMP_POWER_MAX, PUMP_POWER_MIN, STIRRING_TIME_MIN,
)
from .base import AdminView
from ...common import InputMethod

class Settings(AdminView):
    """Edit barbot settings"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self.entries = [
            {"name": "Max. Geschwindigkeit [mm/s]","setting": "max_speed",
                "type": int, "min": 1, "max": 1000},
            {"name": "Max. Beschleunigung [mm/s^2]", "setting": "max_accel",
                "type": int, "min": 1, "max": 1000},
            {"name": "Max Cocktail Größe [cl]", "setting": "max_cocktail_size",
                "type": int, "min": 1, "max": 50},
            {"name": "Leistung Pumpe [%]", "setting": "pump_power",
                "type": int, "min": PUMP_POWER_MIN, "max": PUMP_POWER_MAX},
            {"name": "Leistung Pumpe Sirup [%]", "setting": "pump_power_sirup",
                "type": int, "min": PUMP_POWER_MIN, "max": PUMP_POWER_MAX},
            {"name": "Dauer Reinigung [ms]", "setting": "cleaning_time",
                "type": int, "min": CLEANING_TIME_MIN, "max": CLEANING_TIME_MAX},
            {"name": "Rührer verbunden", "setting": "stirrer_connected",
                "type": bool},
            # Mix has no maximum; 10 s is this screen's own limit
            {"name": "Dauer Rühren [ms]", "setting": "stirring_time",
                "type": int, "min": STIRRING_TIME_MIN, "max": 10000, "step": 1000},
            {"name": "Eis Crucher verbunden", "setting": "ice_crusher_connected",
                "type": bool},
            {"name": "Eis Menge [g]", "setting": "ice_amount",
                "type": int, "min": 1, "max": 300},
            {"name": "Strohhalm Dispenser verbunden", "setting": "straw_dispenser_connected",
                "type": bool},
            {"name": "Zucker Dosierer verbunden", "setting": "sugar_dispenser_connected",
                "type": bool},
            {"name": "Zucker g/Tl", "setting": "sugar_per_unit",
                "type": int, "min": 1, "max": 10},
        ]

        self._add_title_to_fixed_content("Einstellungen")
        self._add_back_button_to_fixed_content()
        self._add_form_defined_by_entries()
        self._add_save_button()

    def _add_form_defined_by_entries(self):
        form_widget = QtWidgets.QWidget()
        form_widget.setLayout(QtWidgets.QGridLayout())
        self._content.layout().addWidget(form_widget)
        row = 0
        config = self.barbot_.config
        for entry in self.entries:
            label = QtWidgets.QLabel(entry["name"])
            if entry["type"] == int:
                edit_widget = QtWidgets.QSpinBox()
                if "min" in entry:
                    edit_widget.setMinimum(entry["min"])
                if "max" in entry:
                    edit_widget.setMaximum(entry["max"])
                if "step" in entry:
                    edit_widget.setSingleStep(entry["step"])
                edit_widget.setValue(getattr(config, entry["setting"]))
                # an event filter, not a replaced enterEvent holding self: that would be a
                # reference cycle that keeps the screen alive after closing (B-047)
                edit_widget.installEventFilter(self)
                #TODO: Numpad only opens if focus is already on the element
            elif entry["type"] == bool:
                edit_widget = QtWidgets.QCheckBox()
                edit_widget.setChecked(getattr(config, entry["setting"]))
            else:
                edit_widget = QtWidgets.QLineEdit()
                edit_widget.setText(getattr(config, entry["setting"]))
            entry["widget"] = edit_widget
            form_widget.layout().addWidget(label, row, 0)
            form_widget.layout().addWidget(edit_widget, row, 1)
            row += 1

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:  # pylint: disable=invalid-name
        """Open the numpad when the finger enters a number field"""
        if event.type() == QtCore.QEvent.Enter and isinstance(watched, QtWidgets.QSpinBox):
            self.open_input_method_trigger.emit(watched, InputMethod.NUMPAD)
        return super().eventFilter(watched, event)

    def _add_save_button(self):
        save_button = QtWidgets.QPushButton("Speichern")
        save_button.setProperty("class", "PrimaryButton")
        save_button.clicked.connect(self._save)
        self._content.layout().addWidget(save_button)

    def _save(self):
        config = self.barbot_.config
        for entry in self.entries:
            if entry["type"] == int:
                setattr(config, entry["setting"], entry["widget"].value())
            elif entry["type"] == bool:
                setattr(config, entry["setting"],
                        entry["widget"].isChecked())
            else:
                setattr(config, entry["setting"], entry["widget"].text())
        self.barbot_.config.save()
        self.barbot_.reconnect()
        self.show_message_trigger.emit(
            "Einstellungen wurden gespeichert, barbot wird neu gestartet")
