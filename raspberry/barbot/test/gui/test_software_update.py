"""Software update from the admin Updates screen (B-046): the installed version, the choice
between the release and the dev build, the confirmation, and how the update ends.
GitHub and pip are replaced: barbot.update's functions are patched."""
# pylint: disable=missing-function-docstring
import threading

import pytest

from barbot import update
from barbot.gui.view.admin import updates
from barbot.update import Channel, KeptWheel, Release, UpdateError

from .machine import Machine, use_temporary_data
from .test_firmware_update import labels, open_updates
from .test_look import fits_the_width

RELEASE = Release(Channel.RELEASE, "v4.8.0", "4.8.0", "https://example.invalid/barbot-4.8.0-py3-none-any.whl")
DEV = Release(Channel.DEV, "dev", "4.8.1.dev3", "https://example.invalid/barbot-4.8.1.dev3-py3-none-any.whl")
PREVIOUS = KeptWheel("4.6.0", "/kept/barbot-4.6.0-py3-none-any.whl")


class FakeGitHub:
    """What update.fetch_release and update.install see"""

    def __init__(self):
        self.installed = "4.7.0"
        self.editable = False
        self.releases = {Channel.RELEASE: RELEASE, Channel.DEV: DEV}
        self.previous = None
        self.install_error = None
        self.installs = []
        self.restarts = 0
        self.release_install = threading.Event()
        self.release_install.set()

    def fetch_release(self, channel):
        result = self.releases[channel]
        if isinstance(result, UpdateError):
            raise result
        return result

    def install(self, release):
        self.release_install.wait(5)
        self.installs.append(release)
        if self.install_error is not None:
            raise self.install_error

    def previous_wheel(self):
        return self.previous

    def restart(self):
        self.restarts += 1


@pytest.fixture(name="github")
def fixture_github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(update, "installed_version", lambda: fake.installed)
    monkeypatch.setattr(update, "is_editable_install", lambda: fake.editable)
    monkeypatch.setattr(update, "fetch_release", fake.fetch_release)
    monkeypatch.setattr(update, "install", fake.install)
    monkeypatch.setattr(update, "install_wheel", fake.install)
    monkeypatch.setattr(update, "previous_wheel", fake.previous_wheel)
    monkeypatch.setattr(updates, "restart_barbot", fake.restart)
    return fake


@pytest.fixture(name="machine")
def fixture_machine(qtbot, monkeypatch, tmp_path):
    use_temporary_data(monkeypatch, tmp_path)
    machine = Machine(qtbot)
    machine.start()
    yield machine
    machine.stop()


def check(machine):
    machine.tap("Nach Updates suchen")
    machine.wait_until(lambda: machine.buttons("Nach Updates suchen")[0].isEnabled())


def test_install_the_release(machine, github):
    open_updates(machine)
    assert "Installiert: 4.7.0" in labels(machine)
    check(machine)
    assert machine.buttons("4.8.0 installieren")
    assert machine.buttons("4.8.1.dev3 installieren")

    machine.tap("4.8.0 installieren")
    question = "\n".join(labels(machine))
    assert "Release 4.8.0 installieren?" in question
    assert "Installiert ist 4.7.0." in question
    machine.tap("Installieren")
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [RELEASE]
    assert "Installiert. BarBot startet neu..." in labels(machine)


def test_from_the_dev_build_back_to_the_release(machine, github):
    github.installed = "4.8.1.dev3"
    open_updates(machine)
    check(machine)
    assert "Entwicklungsversion 4.8.1.dev3 ist installiert." in "\n".join(labels(machine))
    assert not machine.buttons("4.8.1.dev3 installieren")
    machine.tap("4.8.0 installieren")
    machine.tap("Installieren")
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [RELEASE]


def test_the_buttons_wait_while_installing(machine, github):
    github.release_install.clear()
    open_updates(machine)
    check(machine)
    machine.tap("4.8.1.dev3 installieren")
    machine.tap("Installieren")
    assert "4.8.1.dev3 wird installiert. Bitte warten..." in labels(machine)
    assert not machine.buttons("Nach Updates suchen")[0].isEnabled()
    assert not machine.buttons("4.8.0 installieren")
    machine.qtbot.wait(3 * updates.RESULT_POLL_MS)  # the screen looks for a result that isn't there yet
    assert github.restarts == 0
    github.release_install.set()
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [DEV]


def test_every_offer_fits_the_width(machine, github):
    """A long version is offered without scrolling sideways"""
    github.previous = KeptWheel("4.10.11.dev123", "/kept/x.whl")
    github.releases[Channel.DEV] = Release(Channel.DEV, "dev", "4.10.12.dev123", "https://example.invalid/x.whl")
    open_updates(machine)
    check(machine)
    assert machine.buttons("4.10.12.dev123 installieren")
    assert machine.buttons("4.10.11.dev123 wiederherstellen")
    assert fits_the_width(machine.view)


def test_cancel(machine, github):
    open_updates(machine)
    check(machine)
    machine.tap("4.8.0 installieren")
    machine.tap("Abbrechen")
    assert machine.buttons("4.8.0 installieren")
    assert github.installs == []


def test_go_back_to_the_version_before(machine, github):
    github.previous = PREVIOUS
    open_updates(machine)
    machine.tap("4.6.0 wiederherstellen")
    question = "\n".join(labels(machine))
    assert "Vorherige Version 4.6.0 wiederherstellen?" in question
    assert "Installiert ist 4.7.0." in question
    machine.tap("Wiederherstellen")
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [PREVIOUS]


def test_no_version_before(machine, github):
    open_updates(machine)
    assert not [b for b in machine.buttons() if b.text().endswith("wiederherstellen")]


def test_a_version_that_does_not_start_is_reported(machine, github):
    """update.install went back to the version before: the app keeps running, no restart"""
    github.previous = PREVIOUS
    github.release_install.clear()
    github.install_error = UpdateError("4.8.0 startet nicht. 4.7.0 wurde wiederhergestellt.")
    open_updates(machine)
    check(machine)
    machine.tap("4.8.0 installieren")
    machine.tap("Installieren")
    assert not machine.buttons("4.6.0 wiederherstellen")[0].isEnabled()
    github.release_install.set()
    machine.wait_until(lambda: "4.8.0 startet nicht. 4.7.0 wurde wiederhergestellt." in labels(machine))
    assert github.restarts == 0
    assert machine.buttons("4.6.0 wiederherstellen")[0].isEnabled()


def test_a_failed_install_is_shown_and_nothing_restarts(machine, github):
    github.install_error = UpdateError("Installation fehlgeschlagen: ERROR: no space left")
    open_updates(machine)
    check(machine)
    machine.tap("4.8.0 installieren")
    machine.tap("Installieren")
    machine.wait_until(lambda: "Installation fehlgeschlagen: ERROR: no space left" in labels(machine))
    assert github.restarts == 0
    assert machine.buttons("Nach Updates suchen")[0].isEnabled()


def test_a_channel_that_cannot_be_read(machine, github):
    github.releases[Channel.DEV] = UpdateError("Entwicklungsversion: nicht vorhanden")
    open_updates(machine)
    check(machine)
    assert "Entwicklungsversion: nicht vorhanden" in labels(machine)
    assert machine.buttons("4.8.0 installieren")
    assert not machine.buttons("4.8.1.dev3 installieren")
    assert "Entwicklungsversion" not in labels(machine)


def test_an_editable_install_is_not_updated_here(machine, github):
    github.editable = True
    open_updates(machine)
    assert "Entwicklungsinstallation: Update mit git und install.sh." in labels(machine)
    assert not machine.buttons("Nach Updates suchen")


def test_closing_the_screen_while_checking(machine, github, monkeypatch):
    """The answer may come after the screen is gone"""
    finished = threading.Event()
    original = github.fetch_release

    def slow_fetch(channel):
        finished.wait(5)
        return original(channel)
    monkeypatch.setattr(update, "fetch_release", slow_fetch)
    open_updates(machine)
    view = machine.view
    machine.tap("Nach Updates suchen")
    machine.tap("‹ Admin")
    assert machine.view is not view
    view.deleteLater()
    machine.wait_until(lambda: not shiboken_alive(view))
    finished.set()
    machine.qtbot.wait(50)  # the answer finds no screen and is dropped


def shiboken_alive(widget) -> bool:
    try:
        widget.objectName()
        return True
    except RuntimeError:
        return False


@pytest.mark.parametrize("step", ["check", "install"])
def test_an_unexpected_error_does_not_leave_the_screen_waiting(machine, github, monkeypatch, step):
    def broken(*_):
        raise TypeError("a bug")
    monkeypatch.setattr(update, "fetch_release" if step == "check" else "install", broken)
    open_updates(machine)
    machine.tap("Nach Updates suchen")
    if step == "install":
        machine.wait_until(lambda: machine.buttons("4.8.0 installieren"))
        machine.tap("4.8.0 installieren")
        machine.tap("Installieren")
    machine.wait_until(lambda: "Unerwarteter Fehler" in "\n".join(labels(machine)))
    assert machine.buttons("Nach Updates suchen")[0].isEnabled()
    assert github.restarts == 0
