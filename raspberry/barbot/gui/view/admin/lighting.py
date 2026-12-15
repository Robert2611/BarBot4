from typing import Callable, Dict, List, Union

from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot
from barbot.logic.communication import LEDMode, PlatformLEDMode
from barbot.logic.config.barbot_config import BarBotConfig
from barbot.logic.core.lighting import OLD_FIRMWARE_DEFAULT
from .base import AdminView
from ...common import section_title
from ...controls.brightness import BrightnessControl
from ...controls.list_selector import SelectorButton

# German names of the modes, in the order the selectors list them
STRIP_MODE_NAMES: Dict[LEDMode, str] = {
    LEDMode.OFF: "Aus",
    LEDMode.CONTINOUS: "Dauerlicht grün",
    LEDMode.BLINK: "Blinken gelb",
    LEDMode.RAINBOW: "Regenbogen",
    LEDMode.RAINBOW_SLOW: "Regenbogen langsam",
    LEDMode.BREATHING: "Atmen",
    LEDMode.TWINKLE: "Funkeln",
    LEDMode.POSITION_WATERFALL: "Wellen zur Plattform",
    LEDMode.DRINK_READY: "Wellen von der Plattform",
    LEDMode.DRAFT_POSITION: "Wellen zur Pumpe",
    LEDMode.COLOR_DRAFT: "Wellen in Zutatenfarbe",
    LEDMode.PROGRESS: "Fortschrittsbalken",
    LEDMode.COLOR_PULSE: "Pulsieren an der Station",
    LEDMode.ERROR_PULSE: "Rot pulsieren",
}
PLATFORM_MODE_NAMES: Dict[PlatformLEDMode, str] = {
    PlatformLEDMode.OFF: "Aus",
    PlatformLEDMode.CONTINOUS: "Dauerlicht",
    PlatformLEDMode.BLINK: "Blinken",
    PlatformLEDMode.ROTATE: "Drehen",
    PlatformLEDMode.CHASE: "Kreisen",
    PlatformLEDMode.PULSING: "Pulsieren",
}

# (title, config field) per selector, see logic/core/lighting.py
STRIP_ROWS = [
    ("Bereit", "led_idle"),
    ("Mischen", "led_mixing"),
    ("Fertig", "led_done"),
    ("Eis", "led_crushing"),
    ("Rühren", "led_stirring"),
    ("Zucker", "led_sugar"),
    ("Fehler", "led_error"),
]
PLATFORM_ROWS = [
    ("Bereit", "platform_led_idle"),
    ("Glas abstellen", "platform_led_place_glass"),
    ("Mischen", "platform_led_mixing"),
    ("Fertig", "platform_led_done"),
]

Mode = Union[LEDMode, PlatformLEDMode]


def _mode_items(names: Dict[Mode, str], supported: List[Mode], current: Mode) -> Callable[[], list]:
    """The selector's item function. It holds only the modes, not the screen
    (B-047): the modes the board shows, and the current one even if it doesn't"""
    items = [(name, mode) for mode, name in names.items() if mode in supported or mode == current]
    return lambda: items


class Lighting(AdminView):
    """Licht & Bildschirm: choose the LED modes of the strip and the platform for each
    situation (B-055); choosing one shows it for a few seconds. The display's brightness
    (B-057) is here too since B-060, and saves itself."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)
        self._selectors: Dict[str, SelectorButton] = {}

        self._show_admin_page("Licht & Bildschirm")
        self._add_rows("Lichtleiste", STRIP_ROWS, LEDMode, STRIP_MODE_NAMES,
                       barbot.supported_strip_modes(), barbot.preview_strip_mode)
        self._add_rows("Plattform", PLATFORM_ROWS, PlatformLEDMode, PLATFORM_MODE_NAMES,
                       barbot.supported_platform_modes(), barbot.preview_platform_mode)
        self._add_save_button()
        self._content.layout().addWidget(section_title("Bildschirm"))
        self._content.layout().addWidget(BrightnessControl(barbot.config))
        self._add_dummy_widget_to_content()

    def _add_rows(self, title: str, rows, modes, names: Dict[Mode, str], supported: List[Mode],
                  preview: Callable[[Mode], None]):
        self._content.layout().addWidget(section_title(title))
        form = QtWidgets.QWidget()
        form.setLayout(QtWidgets.QGridLayout())
        self._content.layout().addWidget(form)
        config = self.barbot_.config
        for row, (label, field) in enumerate(rows):
            current = modes[getattr(config, field)]
            if current not in supported and getattr(config, field) == getattr(BarBotConfig, field) \
                    and field in OLD_FIRMWARE_DEFAULT:
                # an untouched default older firmware doesn't show: what the strip shows instead
                current = OLD_FIRMWARE_DEFAULT[field]
            selector = SelectorButton(names[current], _mode_items(names, supported, current),
                                      initial_data=current)
            selector.request_selection_trigger.connect(self.open_input_method_trigger.emit)
            # show what was chosen, as long as the bot is idle
            selector.selection_changed.connect(preview)
            form.layout().addWidget(QtWidgets.QLabel(label), row, 0)
            form.layout().addWidget(selector, row, 1)
            self._selectors[field] = selector

    def selector(self, field: str) -> SelectorButton:
        """The selector of a config field, e.g. 'led_idle'"""
        return self._selectors[field]

    def _add_save_button(self):
        save_button = QtWidgets.QPushButton("Speichern")
        save_button.setProperty("class", "PrimaryButton")
        save_button.clicked.connect(self._save)
        self._content.layout().addWidget(save_button)

    def _save(self):
        config = self.barbot_.config
        for field, selector in self._selectors.items():
            setattr(config, field, selector.currentData().name)
        config.save()
        self.barbot_.end_light_preview()
        self.show_message_trigger.emit("Beleuchtung wurde gespeichert")
