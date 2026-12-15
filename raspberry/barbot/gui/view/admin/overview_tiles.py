"""Buttons with a name and a subtitle (B-060)"""
from PyQt5 import QtWidgets, QtCore


def tile(title: str, subtitle: str, css_class: str) -> QtWidgets.QPushButton:
    """A button with its name and, below it in small type, what is behind it. The name is
    the button's text, the subtitle a label inside it."""
    button = QtWidgets.QPushButton(title)
    button.setProperty("class", css_class)
    button.setLayout(QtWidgets.QVBoxLayout())
    button.layout().setContentsMargins(14, 0, 14, 7)
    button.layout().addStretch(1)
    label = QtWidgets.QLabel(subtitle)
    label.setProperty("class", "TileSubtitle")
    label.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
    button.layout().addWidget(label)
    button.subtitle = label
    return button
