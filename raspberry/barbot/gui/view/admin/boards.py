"""The mainboard and the extension boards as the admin pages show them (B-060): the status
strip on the overview and the cards on Module"""
from enum import Enum
from typing import List, NamedTuple, Optional
from PyQt5 import QtWidgets, QtCore, QtGui
from barbot.logic import BarBot
from barbot.logic.communication import BoardType
from ...common import qt_icon_from_file_name


class BoardState(Enum):
    """What a board's icon shows"""
    READY = "ready"          # detected and in use
    MISSING = "missing"      # turned on in the settings, but not detected
    UNUSED = "unused"        # turned off (detected or not)


class Board(NamedTuple):
    """An extension board: its type, name, icon and the config field that turns it on,
    None for the balance, which is always used"""
    type: BoardType
    name: str
    icon: str
    setting: Optional[str]


BOARDS: List[Board] = [
    Board(BoardType.BALANCE, "Waage", "balance.png", None),
    Board(BoardType.MIXER, "Rührer", "stir.png", "stirrer_connected"),
    Board(BoardType.CRUSHER, "Eis", "ice.png", "ice_crusher_connected"),
    Board(BoardType.STRAW, "Strohhalm", "straw.png", "straw_dispenser_connected"),
    Board(BoardType.SUGAR, "Zucker", "sugar.png", "sugar_dispenser_connected"),
]

STATE_TEXTS = {BoardState.READY: "Bereit", BoardState.MISSING: "Fehlt",
               BoardState.UNUSED: "Nicht verwendet"}


def board_state(barbot: BarBot, board: Board) -> BoardState:
    """Whether a board is used, and if so whether the mainboard found it"""
    used = board.setting is None or getattr(barbot.config, board.setting)
    if not used:
        return BoardState.UNUSED
    if board.type in barbot.connected_boards:
        return BoardState.READY
    return BoardState.MISSING


def board_icon(file_name: str, size: int, state: BoardState) -> QtWidgets.QLabel:
    """A board's icon, greyed out when the board is not used"""
    label = QtWidgets.QLabel()
    mode = QtGui.QIcon.Disabled if state == BoardState.UNUSED else QtGui.QIcon.Normal
    label.setPixmap(qt_icon_from_file_name(file_name).pixmap(size, size, mode))
    label.setAlignment(QtCore.Qt.AlignCenter)
    label.setProperty("class", "BoardIcon")
    label.setProperty("state", state.value)
    return label
