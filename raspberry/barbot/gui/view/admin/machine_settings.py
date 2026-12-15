from barbot.logic import RecipeCollection, BarBot
from barbot.logic.config.barbot_config import PUMP_POWER_MAX, PUMP_POWER_MIN
from .base import AdminView

# the tuning values, on Einstellungen before B-060
MACHINE_SETTINGS = [
    {"name": "Max. Geschwindigkeit [mm/s]", "setting": "max_speed",
        "type": int, "min": 1, "max": 1000},
    {"name": "Max. Beschleunigung [mm/s^2]", "setting": "max_accel",
        "type": int, "min": 1, "max": 1000},
    {"name": "Max Cocktail Größe [cl]", "setting": "max_cocktail_size",
        "type": int, "min": 1, "max": 50},
    {"name": "Leistung Pumpe [%]", "setting": "pump_power",
        "type": int, "min": PUMP_POWER_MIN, "max": PUMP_POWER_MAX},
    {"name": "Leistung Pumpe Sirup [%]", "setting": "pump_power_sirup",
        "type": int, "min": PUMP_POWER_MIN, "max": PUMP_POWER_MAX},
]


class MachineSettings(AdminView):
    """Maschine: speed, acceleration, pump power and the largest cocktail. The bot sends
    them to the mainboard when it connects, so saving connects again."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)
        self._entries = [dict(entry) for entry in MACHINE_SETTINGS]

        self._show_admin_page("Maschine")
        for entry in self._entries:
            self._content.layout().addWidget(self._setting_row(entry))
        self._add_button("Speichern", self._save, "PrimaryButton")
        self._add_dummy_widget_to_content()

    def _save(self):
        self._store_settings(self._entries)
        self.barbot_.reconnect()
        self.show_message_trigger.emit(
            "Einstellungen wurden gespeichert, barbot wird neu gestartet")
