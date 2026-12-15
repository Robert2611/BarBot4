from typing import Optional
from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot, run_command
from barbot.logic import version as barbot_version
from barbot.logic.config import PORT_COUNT
from barbot.logic.core.states import PRIMING_ML
from barbot.logic.recipes import active_recipe_set
from .base import AdminView
from .boards import BOARDS, BoardState, board_icon, board_state
from ...common import button_row, section_title
from .overview_tiles import tile

from .system import System
from .updates import Updates, firmware_version_text
from .bottles import Bottles
from .recipe_sets import RecipeSets
from .lighting import Lighting
from .cleaning import Cleaning
from .priming import Priming
from .modules import Modules
from .machine_settings import MachineSettings
from .remove_recipe import RemoveRecipe

SHUTDOWN = "Herunterfahren"
# a button reads a single & as the mark of a shortcut key
LIGHT_TITLE = "Licht && Bildschirm"


def short_version(version) -> str:
    """'4.8.0' of '4.8.0.dev3+g1234', '?' when unknown"""
    if not version:
        return "?"
    return str(version).split(".dev")[0].split("+")[0]


class Overview(AdminView):
    """The admin home (B-059): a status strip of the boards, then the pages grouped by how
    often they are needed: the party evening's steps on top, setup and maintenance below"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)
        self._weight_label: Optional[QtWidgets.QLabel] = None
        self._tiles = {}

        self._home = QtWidgets.QWidget()
        self._home.setLayout(QtWidgets.QVBoxLayout())
        self._home.layout().setContentsMargins(0, 0, 0, 0)
        self._content.layout().addWidget(self._home)
        self._add_status_strip()
        self._add_party_evening()
        self._add_setup()
        self._add_maintenance()
        self._home.layout().addStretch(1)
        self._add_shutdown_confirmation()

        self._start_updating_weight()

    # --- status strip -------------------------------------------------------------

    def _add_status_strip(self):
        self.status_strip = QtWidgets.QPushButton()
        self.status_strip.setProperty("class", "BoardStrip")
        self.status_strip.setLayout(QtWidgets.QHBoxLayout())
        self.status_strip.clicked.connect(lambda: self._open(Modules))
        self.board_states = {}
        version = firmware_version_text(self.barbot_.mainboard_firmware_version)
        self._add_chip("plug-on.png", version, BoardState.READY)
        for board in BOARDS:
            state = board_state(self.barbot_, board)
            self.board_states[board.type] = state
            text = "Fehlt" if state == BoardState.MISSING else board.name
            label = self._add_chip(board.icon, text, state)
            if board.setting is None and state == BoardState.READY:
                self._weight_label = label
        self._home.layout().addWidget(self.status_strip)

    def _add_chip(self, icon: str, text: str, state: BoardState) -> QtWidgets.QLabel:
        chip = QtWidgets.QWidget()
        chip.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        chip.setLayout(QtWidgets.QVBoxLayout())
        chip.layout().setContentsMargins(0, 0, 0, 0)
        chip.layout().setSpacing(2)
        chip.layout().addWidget(board_icon(icon, 30, state))
        label = QtWidgets.QLabel(text)
        label.setProperty("class", "BoardChipText")
        label.setProperty("state", state.value)
        label.setAlignment(QtCore.Qt.AlignCenter)
        chip.layout().addWidget(label)
        self.status_strip.layout().addWidget(chip, 1)
        return label

    def _start_updating_weight(self):
        # Timer for updating the current weight display
        self._update_timer = QtCore.QTimer(self)
        # a bound method, not a lambda holding self: that reference cycle leaves the
        # screen to the garbage collector after it is closed, and collecting it
        # crashed Qt (seen in the tests, B-046)
        self._update_timer.timeout.connect(self._request_weight)
        self._update_timer.start(500)

        self._request_weight()

    def _request_weight(self):
        if self._weight_label is not None:
            self.get_weight(self._set_weight_label)

    def _set_weight_label(self, weight):
        text = f"{weight:.0f} g" if weight is not None else "- g"
        try:
            # this would cause a problem if the label was allready deleted
            self._weight_label.setText(text)
        except Exception:  # pylint: disable=broad-except
            pass

    # --- the groups ---------------------------------------------------------------

    def _add_tile(self, view_class, title: str, subtitle: str, css_class: str) -> QtWidgets.QPushButton:
        button = tile(title, subtitle, css_class)
        button.clicked.connect(lambda: self._open(view_class))
        self._tiles[title] = button
        return button

    def _add_party_evening(self):
        layout = self._home.layout()
        layout.addWidget(section_title("Party-Abend"))
        recipe_set = active_recipe_set(self.barbot_.config.recipe_set)
        set_name = recipe_set.name if recipe_set is not None else "keins"
        used = sum(1 for port in range(PORT_COUNT)
                   if self.barbot_.ports.ingredient_at_port(port) is not None)
        grid = QtWidgets.QWidget()
        grid.setLayout(QtWidgets.QGridLayout())
        grid.layout().setContentsMargins(0, 0, 0, 0)
        tiles = [
            (RecipeSets, "1 Rezeptset", f"Aktiv: {set_name}"),
            (Bottles, "2 Flaschen", f"{used} von {PORT_COUNT} belegt"),
            (Priming, "3 Pumpen füllen", f"{PRIMING_ML} ml je Pumpe"),
            (Cleaning, "4 Reinigen", "Links, rechts, einzeln"),
        ]
        for index, (view_class, title, subtitle) in enumerate(tiles):
            grid.layout().addWidget(self._add_tile(view_class, title, subtitle, "AdminTile"),
                                    index // 2, index % 2)
        layout.addWidget(grid)
        shutdown = QtWidgets.QPushButton(SHUTDOWN)
        shutdown.setProperty("class", "PrimaryButton")
        shutdown.clicked.connect(self._show_shutdown_confirmation)
        layout.addWidget(shutdown)

    def _add_setup(self):
        layout = self._home.layout()
        layout.addWidget(section_title("Einrichten"))
        for view_class, title, subtitle in [
            (Modules, "Module", "Rührer, Eis, Strohhalm, Zucker, Waage"),
            (Lighting, LIGHT_TITLE, "LED-Effekte, Helligkeit"),
            (MachineSettings, "Maschine", "Geschwindigkeit, Pumpenleistung, Cocktailgröße"),
        ]:
            layout.addWidget(self._add_tile(view_class, title, subtitle, "AdminRow"))

    def _add_maintenance(self):
        layout = self._home.layout()
        layout.addWidget(section_title("Wartung"))
        # the firmware's version is on the status strip and Module
        update_text = f"Version {short_version(barbot_version)}"
        if self.barbot_.firmware_update_offer() is not None:
            update_text = "Neue Firmware"
        layout.addWidget(button_row(
            self._add_tile(RemoveRecipe, "Rezepte", "löschen", "AdminSmallTile"),
            self._add_tile(Updates, "Updates", update_text, "AdminSmallTile"),
            self._add_tile(System, "System", "Neustart, Fehler", "AdminSmallTile"),
        ))

    def subtitle(self, title: str) -> str:
        """The subtitle of the entry with this name"""
        return self._tiles[title].subtitle.text()

    # --- shutting down --------------------------------------------------------------

    def _add_shutdown_confirmation(self):
        self._confirmation = QtWidgets.QFrame()
        self._confirmation.setProperty("class", "CenterPanel")
        self._confirmation.setLayout(QtWidgets.QVBoxLayout())
        self._confirmation.layout().addWidget(QtWidgets.QLabel("Raspberry Pi herunterfahren?"))
        confirm = QtWidgets.QPushButton("Ja, herunterfahren")
        confirm.setProperty("class", "PrimaryButton")
        confirm.clicked.connect(self._shutdown)
        cancel = QtWidgets.QPushButton("Abbrechen")
        cancel.clicked.connect(self._hide_shutdown_confirmation)
        self._confirmation.layout().addWidget(button_row(confirm, cancel))
        self._confirmation.setVisible(False)
        self._content.layout().addWidget(self._confirmation, 0, QtCore.Qt.AlignCenter)
        self._add_dummy_widget_to_content()

    def _show_shutdown_confirmation(self):
        self._home.setVisible(False)
        self._confirmation.setVisible(True)

    def _hide_shutdown_confirmation(self):
        self._confirmation.setVisible(False)
        self._home.setVisible(True)

    def _shutdown(self):
        run_command("sudo shutdown now")
