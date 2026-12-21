import os
import sys
import platform
import logging
import shlex
from enum import Enum, auto
from PyQt5 import QtGui, QtWidgets, Qt

logger = logging.getLogger(__name__)

class InputMethod(Enum):
    KEYBOARD = auto()
    NUMPAD = auto()
    LIST = auto()

def is_raspberry() -> bool:
    """Check whether we are running on a raspberry pi"""
    if platform.system() != "Linux":
        return False
    try:
        with open("/proc/device-tree/model", "r", encoding="utf-8") as f:
            model = f.read()
            return "Raspberry Pi" in model
    except FileNotFoundError:
        return False

def restart_barbot():
    """Callback to restart the barbot and gui"""
    QtWidgets.QApplication.instance().quit()
    # Re-run the current script with the same arguments
    # os.path.abspath(sys.argv[0]) ensures we use the full path
    args = sys.argv[:]
    args[0] = os.path.abspath(args[0])
    cmd = shlex.join(args)
    # We import run_command here to avoid circular dependency if it was in logic
    from barbot.logic import run_command
    run_command(cmd)

def css_path() -> str:
    """Get the absolute path to the css folder"""
    script_dir = os.path.dirname(__file__)
    return os.path.join(script_dir, "asset")

_loaded_fonts = {}

def load_fonts() -> list:
    """Make the fonts in asset/fonts (Inter) known to Qt, so the stylesheet can use
    them on any system. Loads each file once; returns the font families."""
    folder = os.path.join(css_path(), "fonts")
    for file_name in sorted(os.listdir(folder)):
        if not file_name.endswith(".otf") or file_name in _loaded_fonts:
            continue
        font_id = QtGui.QFontDatabase.addApplicationFont(os.path.join(folder, file_name))
        if font_id < 0:
            logger.warning("Could not load the font %s", file_name)
            continue
        _loaded_fonts[file_name] = QtGui.QFontDatabase.applicationFontFamilies(font_id)
    return sorted({family for families in _loaded_fonts.values() for family in families})

def engrave(widget: QtWidgets.QWidget):
    """Make dark text look engraved into the steel: a light edge one pixel below it"""
    effect = QtWidgets.QGraphicsDropShadowEffect(widget)
    effect.setOffset(0, 1)
    effect.setBlurRadius(0)
    effect.setColor(QtGui.QColor(190, 192, 196, 200))
    widget.setGraphicsEffect(effect)

def section_title(text: str) -> QtWidgets.QLabel:
    """The title of a part of a page, like a small label plate (class SectionTitle)"""
    label = QtWidgets.QLabel(text)
    label.setProperty("class", "SectionTitle")
    return label


def button_row(*buttons: QtWidgets.QPushButton) -> QtWidgets.QWidget:
    """Buttons side by side, each as wide as the others"""
    row = QtWidgets.QWidget()
    row.setLayout(QtWidgets.QHBoxLayout())
    row.layout().setContentsMargins(0, 0, 0, 0)
    for button in buttons:
        row.layout().addWidget(button, 1)
    return row


def qt_icon_from_file_name(file_name) -> Qt.QIcon:
    """Get a QtIcon from containing an image located at a given path.
    :param file_name: Path to the image file"""
    script_dir = os.path.dirname(__file__)
    path = os.path.join(script_dir, "asset", file_name)
    return Qt.QIcon(path)

def move_widget_to_bottom_of_screen(window: QtWidgets.QWidget, reference_widget: QtWidgets.QWidget = None):
    """Move a widget to the bottom of the screen (or reference widget).
    A child of the reference widget is placed in its coordinates."""
    if reference_widget is not None and window.parentWidget() is reference_widget:
        ref_geo = reference_widget.rect()
    elif reference_widget is not None:
        ref_geo = reference_widget.geometry()
    else:
        ref_geo = Qt.QApplication.desktop().availableGeometry()
    
    # Use sizeHint but respect maximum size constraints
    size = window.sizeHint()
    if window.maximumHeight() < size.height():
        size.setHeight(window.maximumHeight())
    if window.maximumWidth() < size.width():
        size.setWidth(window.maximumWidth())

    desired = Qt.QRect(Qt.QPoint(0, 0), size)
    desired.moveBottomRight(ref_geo.bottomRight())
    desired.setLeft(ref_geo.left())
    window.setGeometry(desired)

def set_no_spacing(layout):
    """Set the spacing to zero for a given QtLayout
    :param layout: The layout"""
    layout.setSpacing(0)
    layout.setContentsMargins(0, 0, 0, 0)
