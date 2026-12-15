import logging
import queue
import threading
from typing import Callable, Optional, Union
from PyQt5 import QtWidgets, QtCore
from barbot.logic import RecipeCollection, BarBot
from barbot.firmware import BundledFirmware, bundled_firmware
from barbot.logic.communication.common import FIRMWARE_COMMIT_HEX_DIGITS
from barbot import update
from barbot.update import CHANNEL_NAMES, Channel, KeptWheel, Release, UpdateError
from ...common import restart_barbot, section_title
from .base import AdminView


# how often the screen looks for the result of a check or an install
RESULT_POLL_MS = 100


def firmware_version_text(version, commit: str = None) -> str:
    """A firmware version for the screen, with the commit of a development
    build if known (B-042); None is a build without a known version"""
    text = str(version) if version is not None else "Entwicklungsstand"
    if commit:
        text += f" ({commit[:FIRMWARE_COMMIT_HEX_DIGITS]})"
    return text


class Updates(AdminView):
    """The software update from GitHub (B-046) and the mainboard firmware update (B-038)"""
    def __init__(self, barbot: BarBot, recipes: RecipeCollection):
        super().__init__(barbot, recipes)

        self._offer: BundledFirmware = None
        # what the confirmation's button starts: a release to install, the kept wheel of the
        # version before, or None for the firmware.
        # No callables on self: a lambda holding self makes a reference cycle, and the garbage
        # collector may then delete the screen from another thread, which crashes Qt.
        self._confirmed_release: Optional[Union[Release, KeptWheel]] = None
        self._previous: Optional[KeptWheel] = None
        self._releases: dict = {}
        self._results: Optional[queue.Queue] = None
        self._result_handler = ""
        self._result_timer = QtCore.QTimer(self)
        self._result_timer.timeout.connect(self._collect_result)

        self._show_admin_page("Updates")
        self._add_confirmation()
        self._updates = QtWidgets.QWidget()
        self._updates.setLayout(QtWidgets.QVBoxLayout())
        self._content.layout().addWidget(self._updates, 1)
        self._add_software_update_section()
        self._firmware_section = None
        self._add_firmware_section()
        self._updates.layout().addStretch(1)

    def showEvent(self, event):  # pylint: disable=invalid-name
        """After a firmware update the app comes back to this screen: show the
        board's new version, and no update to the version it already runs"""
        self._add_firmware_section()
        super().showEvent(event)

    def _add_firmware_section(self):
        """Mainboard and bundled firmware version, and the update button (B-038)"""
        section = QtWidgets.QWidget()
        section.setLayout(QtWidgets.QVBoxLayout())
        section.layout().setContentsMargins(0, 0, 0, 0)
        if self._firmware_section is None:
            self._updates.layout().addWidget(section)
        else:
            self._updates.layout().replaceWidget(self._firmware_section, section)
            self._firmware_section.setParent(None)
            self._firmware_section.deleteLater()
        self._firmware_section = section
        layout = section.layout()
        layout.addWidget(section_title("Firmware"))
        board = firmware_version_text(self.barbot_.mainboard_firmware_version, self.barbot_.mainboard_firmware_commit)
        layout.addWidget(QtWidgets.QLabel(f"Mainboard: {board}"))
        bundled = bundled_firmware()
        if bundled is None:
            layout.addWidget(QtWidgets.QLabel("Mitgeliefert: keine"))
        else:
            bundled_text = firmware_version_text(bundled.firmware_version, bundled.commit)
            layout.addWidget(QtWidgets.QLabel(f"Mitgeliefert: {bundled_text}"))

        self._offer = self.barbot_.firmware_update_offer()
        if self._offer is not None:
            button = QtWidgets.QPushButton("Firmware aktualisieren")
            button.clicked.connect(self._show_firmware_confirmation)
            layout.addWidget(button)
        elif bundled is not None and not self.barbot_.supports_firmware_update:
            layout.addWidget(QtWidgets.QLabel("Diese Firmware kann nur per USB aktualisiert werden."))
        elif bundled is not None:
            layout.addWidget(QtWidgets.QLabel("Die Firmware ist aktuell."))

    def _add_software_update_section(self):
        """The installed version and the update from GitHub (B-046)"""
        layout = self._updates.layout()
        layout.addWidget(section_title("Software"))
        version = update.installed_version() or "unbekannt"
        layout.addWidget(QtWidgets.QLabel(f"Installiert: {version}"))
        if update.is_editable_install():
            layout.addWidget(QtWidgets.QLabel("Entwicklungsinstallation: Update mit git und install.sh."))
            return
        self._check_button = QtWidgets.QPushButton("Nach Updates suchen")
        self._check_button.clicked.connect(self._check_for_updates)
        layout.addWidget(self._check_button)
        self._update_status = QtWidgets.QLabel()
        self._update_status.setWordWrap(True)
        self._update_status.setVisible(False)
        layout.addWidget(self._update_status)
        # what can be installed: the name above, the button with the version below it,
        # so a long development version still fits the screen
        self._channel_rows = {}
        for channel in Channel:
            label = QtWidgets.QLabel(CHANNEL_NAMES[channel])
            button = QtWidgets.QPushButton()
            button.clicked.connect(self._channel_button_clicked)
            layout.addWidget(label)
            layout.addWidget(button)
            self._channel_rows[channel] = (label, button)
            self._show_channel(channel, None)
        # going back after an update (B-046 step 4)
        self._previous = update.previous_wheel()
        self._previous_label = QtWidgets.QLabel("Vorherige Version")
        self._previous_button = QtWidgets.QPushButton()
        if self._previous is not None:
            self._previous_button.setText(f"{self._previous.version} wiederherstellen")
        self._previous_label.setVisible(self._previous is not None)
        self._previous_button.setVisible(self._previous is not None)
        self._previous_button.clicked.connect(self._show_previous_confirmation)
        layout.addWidget(self._previous_label)
        layout.addWidget(self._previous_button)

    def _show_channel(self, channel: Channel, release: Optional[Release]):
        """Offer this release of the channel, or hide the channel's row (None)"""
        label, button = self._channel_rows[channel]
        if release is not None:
            button.setText(f"{release.version} installieren")
        label.setVisible(release is not None)
        button.setVisible(release is not None)

    def _set_software_buttons_enabled(self, enabled: bool):
        """The buttons that start a check or an install; disabled while one runs"""
        self._check_button.setEnabled(enabled)
        self._previous_button.setEnabled(enabled)

    def _channel_button_clicked(self):
        for channel, (_, button) in self._channel_rows.items():
            if button is self.sender():
                self._show_software_confirmation(channel)

    def _show_update_status(self, text: str):
        self._update_status.setText(text)
        self._update_status.setVisible(bool(text))

    def _run_in_background(self, work: Callable, argument, handler: str):
        """Run work(argument) in a thread (it waits for the network or pip), then the method named
        handler with the result in the GUI thread; the result is work's return value or its
        UpdateError. Only one runs at a time: the buttons are disabled meanwhile.

        The thread holds nothing of the screen, only a queue: emitting a signal of a screen that
        was closed meanwhile can crash Qt. The screen's timer collects the result and stops with
        the screen. Handlers are named, not stored as callables: a callable holding self would
        make a reference cycle, and the garbage collector may then delete the screen from
        another thread, which crashes Qt too."""
        results = queue.Queue()

        def target():
            try:
                results.put(work(argument))
            except UpdateError as e:
                results.put(e)
            except Exception:  # pylint: disable=broad-except
                # anything else must not leave the screen waiting with its buttons disabled
                logging.exception("Software update: unexpected error")
                results.put(UpdateError("Unerwarteter Fehler"))
        self._results = results
        self._result_handler = handler
        threading.Thread(target=target, daemon=True).start()
        self._result_timer.start(RESULT_POLL_MS)

    def _collect_result(self):
        try:
            result = self._results.get_nowait()
        except queue.Empty:
            return
        self._result_timer.stop()
        getattr(self, self._result_handler)(result)

    def _check_for_updates(self):
        self._set_software_buttons_enabled(False)
        for channel in Channel:
            self._show_channel(channel, None)
        self._show_update_status("Suche nach Updates...")

        self._run_in_background(_fetch_all_releases, None, "_show_releases")

    def _show_releases(self, found):
        """found: the release or UpdateError of every channel, or one UpdateError for the whole check"""
        self._set_software_buttons_enabled(True)
        if isinstance(found, UpdateError):
            self._show_update_status(str(found))
            return
        installed = update.installed_version()
        self._releases = {}
        notes = []
        for channel, result in found.items():
            name = CHANNEL_NAMES[channel]
            if isinstance(result, UpdateError):
                notes.append(str(result))
            elif result.version == installed:
                notes.append(f"{name} {result.version} ist installiert.")
            else:
                self._releases[channel] = result
                self._show_channel(channel, result)
        self._show_update_status("\n".join(notes))

    def _show_software_confirmation(self, channel: Channel):
        release: Release = self._releases[channel]
        text = f"{CHANNEL_NAMES[channel]} {release.version} installieren?\n"
        text += f"Installiert ist {update.installed_version() or 'eine unbekannte Version'}.\n\n"
        text += "Die Software wird aus dem Internet geladen und startet danach neu."
        self._confirmed_release = release
        self._show_confirmation(text, "Installieren")

    def _show_previous_confirmation(self):
        text = f"Vorherige Version {self._previous.version} wiederherstellen?\n"
        text += f"Installiert ist {update.installed_version() or 'eine unbekannte Version'}.\n\n"
        text += "Die Software startet danach neu."
        self._confirmed_release = self._previous
        self._show_confirmation(text, "Wiederherstellen")

    def _start_software_update(self, release: Union[Release, KeptWheel]):
        """Install a release from GitHub or the kept wheel of the version before"""
        self._set_software_buttons_enabled(False)
        for channel in Channel:
            self._show_channel(channel, None)
        self._show_update_status(f"{release.version} wird installiert. Bitte warten...")
        work = _install if isinstance(release, Release) else _install_wheel
        self._run_in_background(work, release, "_software_update_finished")

    def _software_update_finished(self, result):
        if isinstance(result, UpdateError):
            self._set_software_buttons_enabled(True)
            self._show_update_status(str(result))
            return
        self._show_update_status("Installiert. BarBot startet neu...")
        restart_barbot()

    def _add_confirmation(self):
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

        self._confirm_button = QtWidgets.QPushButton()
        self._confirm_button.clicked.connect(self._confirm)
        row.layout().addWidget(self._confirm_button)

        cancel_button = QtWidgets.QPushButton("Abbrechen")
        cancel_button.clicked.connect(self._hide_confirmation)
        row.layout().addWidget(cancel_button)

    def _show_confirmation(self, text: str, button_text: str):
        self._confirmation_label.setText(text)
        self._confirm_button.setText(button_text)
        self._updates.setVisible(False)
        self._confirmation_dialog.setVisible(True)

    def _hide_confirmation(self):
        self._confirmation_dialog.setVisible(False)
        self._updates.setVisible(True)

    def _confirm(self):
        self._hide_confirmation()
        if self._confirmed_release is not None:
            self._start_software_update(self._confirmed_release)
        else:
            self._start_firmware_update()

    def _show_firmware_confirmation(self):
        text = "Firmware des Mainboards aktualisieren?\n"
        text += "Von " + firmware_version_text(self.barbot_.mainboard_firmware_version,
                                               self.barbot_.mainboard_firmware_commit)
        text += f" auf {firmware_version_text(self._offer.firmware_version, self._offer.commit)}.\n\n"
        text += "Danach startet das Mainboard neu und die Plattform fährt zum Start.\n"
        text += "Bitte die Plattform frei halten."
        self._confirmed_release = None
        self._show_confirmation(text, "Aktualisieren")

    def _start_firmware_update(self):
        self.barbot_.start_firmware_update(self._offer)


def _fetch_all_releases(_) -> dict:
    """The newest release of every channel, or the UpdateError that came instead"""
    found = {}
    for channel in Channel:
        try:
            found[channel] = update.fetch_release(channel)
        except UpdateError as e:
            found[channel] = e
    return found


def _install(release: Release):
    update.install(release)


def _install_wheel(wheel: KeptWheel):
    update.install_wheel(wheel)
