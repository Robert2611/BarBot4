from PyQt5 import QtWidgets
from barbot.logic import RecipeCollection, BarBot, run_command
from .base import AdminView
from ...common import button_row, restart_barbot, section_title


class System(AdminView):
    """Reboot the Pi, and the things only needed when looking for a fault: restart or
    close the app, forget the mainboard's address. Shutting down is on the admin home
    and the brightness on Licht & Bildschirm (B-060)."""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)
        self._show_admin_page("System")
        layout = self._content.layout()

        layout.addWidget(section_title("Raspberry Pi"))
        reboot = QtWidgets.QPushButton("Neu starten")
        reboot.clicked.connect(lambda: run_command("sudo reboot"))
        layout.addWidget(reboot)

        layout.addWidget(section_title("Fehlersuche"))
        restart = QtWidgets.QPushButton("App neu starten")
        restart.clicked.connect(restart_barbot)
        close = QtWidgets.QPushButton("App schließen")
        close.clicked.connect(QtWidgets.QApplication.instance().quit)
        layout.addWidget(button_row(restart, close))
        reset_mac = QtWidgets.QPushButton("MAC-Adresse zurücksetzen")
        reset_mac.clicked.connect(self._reset_mac)
        layout.addWidget(reset_mac)
        self._add_dummy_widget_to_content()

    def _reset_mac(self):
        """Forget the mainboard, so the bot searches for it again"""
        self.barbot_.config.mac_address = ""
        self.barbot_.config.save()
        self.barbot_.reconnect()
