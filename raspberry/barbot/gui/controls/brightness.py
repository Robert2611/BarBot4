"""A slider for the display's brightness (B-057)"""
from PyQt5 import QtWidgets, QtCore
from barbot.backlight import BRIGHTNESS_MAX, BRIGHTNESS_MIN, BacklightError, find_backlight
from barbot.logic.config import BarBotConfig

# the setting is saved this long after the finger stopped, not on every step of the slider
SAVE_DELAY_MS = 500
NO_BACKLIGHT = "Die Helligkeit dieses Displays lässt sich nicht einstellen."


class BrightnessControl(QtWidgets.QWidget):
    """Sets the backlight while the slider moves and saves it in the config.

    Holds the config, never a screen: it is a child of one (B-047). A save that
    is still waiting when the screen closes runs then, so leaving the screen
    right after moving the slider keeps the value."""

    def __init__(self, config: BarBotConfig):
        super().__init__()
        self._config = config
        self._backlight = find_backlight()
        self.setLayout(QtWidgets.QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)

        self.label = QtWidgets.QLabel()
        self.layout().addWidget(self.label)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self.slider.setRange(BRIGHTNESS_MIN, BRIGHTNESS_MAX)
        self.slider.setSingleStep(5)
        self.slider.setPageStep(10)
        self.slider.setValue(config.screen_brightness)
        self.slider.valueChanged.connect(self._brightness_changed)
        self.layout().addWidget(self.slider)
        self.error = QtWidgets.QLabel()
        self.error.setProperty("class", "HasError")
        self.error.setVisible(False)
        self.layout().addWidget(self.error)

        self._save_timer = QtCore.QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._save)
        # not a method: when 'destroyed' is sent, the control is already half gone
        self.destroyed.connect(_save_if_pending(config, self._save_timer))

        if self._backlight is None:
            self.label.setText(NO_BACKLIGHT)
            self.slider.setVisible(False)
        else:
            self._show_value(config.screen_brightness)

    def _show_value(self, percent: int):
        self.label.setText(f"Helligkeit: {percent} %")

    def _brightness_changed(self, percent: int):
        self._show_value(percent)
        try:
            self._backlight.set_percent(percent)
        except BacklightError as e:
            self.error.setText(str(e))
            self.error.setVisible(True)
            return
        self.error.setVisible(False)
        self._config.screen_brightness = percent
        self._save_timer.start(SAVE_DELAY_MS)

    def _save(self):
        self._config.save()


def _save_if_pending(config: BarBotConfig, timer: QtCore.QTimer):
    """A slot that saves the config if the timer has not done it yet; it holds
    the config and the timer, never the control (B-047)"""
    def save():
        if timer.isActive():
            timer.stop()
            config.save()
    return save
