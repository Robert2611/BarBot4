from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot
from barbot.firmware import BundledFirmware, bundled_firmware
from .base import AdminView
from ..base import View


def firmware_version_text(version) -> str:
    """A firmware version for the screen; None is a build without a known version"""
    return str(version) if version is not None else "Entwicklungsstand"


class System(AdminView):
    """Control the whole barbot system"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._offer: BundledFirmware = None

        self._add_title_to_fixed_content("System")
        self._add_back_button_to_fixed_content()
        self._add_firmware_confirmation()
        self._system = QtWidgets.QWidget()
        self._content.layout().addWidget(self._system, 1)
        self._add_firmware_section()
        View.set_system_view(self._system, self.barbot_)

    def _add_firmware_section(self):
        """Mainboard and bundled firmware version, and the update button (B-038)"""
        self._system.setLayout(QtWidgets.QVBoxLayout())
        layout = self._system.layout()
        layout.addWidget(QtWidgets.QLabel("Mainboard Firmware"))
        layout.addWidget(QtWidgets.QLabel(f"Mainboard: {self.barbot_.mainboard_firmware_version}"))
        bundled = bundled_firmware()
        if bundled is None:
            layout.addWidget(QtWidgets.QLabel("Mitgeliefert: keine"))
        else:
            layout.addWidget(QtWidgets.QLabel(f"Mitgeliefert: {firmware_version_text(bundled.firmware_version)}"))

        self._offer = self.barbot_.firmware_update_offer()
        if self._offer is not None:
            button = QtWidgets.QPushButton("Firmware aktualisieren")
            button.clicked.connect(self._show_firmware_confirmation)
            layout.addWidget(button)
        elif bundled is not None and not self.barbot_.supports_firmware_update:
            layout.addWidget(QtWidgets.QLabel("Diese Firmware kann nur per USB aktualisiert werden."))
        elif bundled is not None:
            layout.addWidget(QtWidgets.QLabel("Die Firmware ist aktuell."))

    def _add_firmware_confirmation(self):
        self._confirmation_dialog = QtWidgets.QWidget()
        self._confirmation_dialog.setLayout(QtWidgets.QGridLayout())
        self._confirmation_dialog.setVisible(False)
        self._content.layout().addWidget(self._confirmation_dialog, 1)

        center_box = QtWidgets.QFrame()
        center_box.setLayout(QtWidgets.QVBoxLayout())
        self._confirmation_dialog.layout().addWidget(center_box, 0, 0, QtCore.Qt.AlignCenter)

        self._confirmation_label = QtWidgets.QLabel()
        center_box.layout().addWidget(self._confirmation_label)

        row = QtWidgets.QWidget()
        row.setLayout(QtWidgets.QHBoxLayout())
        center_box.layout().addWidget(row)

        ok_button = QtWidgets.QPushButton("Aktualisieren")
        ok_button.clicked.connect(self._start_firmware_update)
        row.layout().addWidget(ok_button)

        cancel_button = QtWidgets.QPushButton("Abbrechen")
        cancel_button.clicked.connect(self._hide_firmware_confirmation)
        row.layout().addWidget(cancel_button)

    def _show_firmware_confirmation(self):
        text = "Firmware des Mainboards aktualisieren?\n"
        text += f"Von {self.barbot_.mainboard_firmware_version}"
        text += f" auf {firmware_version_text(self._offer.firmware_version)}.\n\n"
        text += "Danach startet das Mainboard neu und die Plattform fährt zum Start.\n"
        text += "Bitte die Plattform frei halten."
        self._confirmation_label.setText(text)
        self._system.setVisible(False)
        self._confirmation_dialog.setVisible(True)

    def _hide_firmware_confirmation(self):
        self._confirmation_dialog.setVisible(False)
        self._system.setVisible(True)

    def _start_firmware_update(self):
        self._hide_firmware_confirmation()
        self.barbot_.start_firmware_update(self._offer)
