"""Software update from the admin System screen (B-046): the installed version, the choice
between the release and the dev build, the confirmation, and how the update ends.
GitHub and pip are replaced: barbot.update's functions are patched."""
# pylint: disable=missing-function-docstring
import threading

import pytest

from barbot import update
from barbot.gui.view.admin import system
from barbot.update import Channel, Release, UpdateError

from .machine import Machine, use_temporary_data
from .test_firmware_update import labels, open_system

RELEASE = Release(Channel.RELEASE, "v4.8.0", "4.8.0", "https://example.invalid/barbot-4.8.0-py3-none-any.whl")
DEV = Release(Channel.DEV, "dev", "4.8.1.dev3", "https://example.invalid/barbot-4.8.1.dev3-py3-none-any.whl")


class FakeGitHub:
    """What update.fetch_release and update.install see"""

    def __init__(self):
        self.installed = "4.7.0"
        self.editable = False
        self.releases = {Channel.RELEASE: RELEASE, Channel.DEV: DEV}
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

    def restart(self):
        self.restarts += 1


@pytest.fixture(name="github")
def fixture_github(monkeypatch):
    fake = FakeGitHub()
    monkeypatch.setattr(update, "installed_version", lambda: fake.installed)
    monkeypatch.setattr(update, "is_editable_install", lambda: fake.editable)
    monkeypatch.setattr(update, "fetch_release", fake.fetch_release)
    monkeypatch.setattr(update, "install", fake.install)
    monkeypatch.setattr(system, "restart_barbot", fake.restart)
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
    open_system(machine)
    assert "Installiert: 4.7.0" in labels(machine)
    check(machine)
    assert machine.buttons("Release 4.8.0 installieren")
    assert machine.buttons("Entwicklungsversion 4.8.1.dev3 installieren")

    machine.tap("Release 4.8.0 installieren")
    question = "\n".join(labels(machine))
    assert "Release 4.8.0 installieren?" in question
    assert "Installiert ist 4.7.0." in question
    machine.tap("Installieren")
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [RELEASE]
    assert "Installiert. BarBot startet neu..." in labels(machine)


def test_from_the_dev_build_back_to_the_release(machine, github):
    github.installed = "4.8.1.dev3"
    open_system(machine)
    check(machine)
    assert "Entwicklungsversion 4.8.1.dev3 ist installiert." in "\n".join(labels(machine))
    assert not machine.buttons("Entwicklungsversion 4.8.1.dev3 installieren")
    machine.tap("Release 4.8.0 installieren")
    machine.tap("Installieren")
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [RELEASE]


def test_the_buttons_wait_while_installing(machine, github):
    github.release_install.clear()
    open_system(machine)
    check(machine)
    machine.tap("Entwicklungsversion 4.8.1.dev3 installieren")
    machine.tap("Installieren")
    assert "4.8.1.dev3 wird installiert. Bitte warten..." in labels(machine)
    assert not machine.buttons("Nach Updates suchen")[0].isEnabled()
    assert not machine.buttons("Release 4.8.0 installieren")
    machine.qtbot.wait(3 * system.RESULT_POLL_MS)  # the screen looks for a result that isn't there yet
    assert github.restarts == 0
    github.release_install.set()
    machine.wait_until(lambda: github.restarts == 1)
    assert github.installs == [DEV]


def test_cancel(machine, github):
    open_system(machine)
    check(machine)
    machine.tap("Release 4.8.0 installieren")
    machine.tap("Abbrechen")
    assert machine.buttons("Release 4.8.0 installieren")
    assert github.installs == []


def test_a_failed_install_is_shown_and_nothing_restarts(machine, github):
    github.install_error = UpdateError("Installation fehlgeschlagen: ERROR: no space left")
    open_system(machine)
    check(machine)
    machine.tap("Release 4.8.0 installieren")
    machine.tap("Installieren")
    machine.wait_until(lambda: "Installation fehlgeschlagen: ERROR: no space left" in labels(machine))
    assert github.restarts == 0
    assert machine.buttons("Nach Updates suchen")[0].isEnabled()


def test_a_channel_that_cannot_be_read(machine, github):
    github.releases[Channel.DEV] = UpdateError("Entwicklungsversion: nicht vorhanden")
    open_system(machine)
    check(machine)
    assert "Entwicklungsversion: nicht vorhanden" in labels(machine)
    assert machine.buttons("Release 4.8.0 installieren")
    assert not [b for b in machine.buttons() if b.text().startswith("Entwicklungsversion")]


def test_an_editable_install_is_not_updated_here(machine, github):
    github.editable = True
    open_system(machine)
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
    open_system(machine)
    view = machine.view
    machine.tap("Nach Updates suchen")
    machine.tap("Übersicht")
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
    open_system(machine)
    machine.tap("Nach Updates suchen")
    if step == "install":
        machine.wait_until(lambda: machine.buttons("Release 4.8.0 installieren"))
        machine.tap("Release 4.8.0 installieren")
        machine.tap("Installieren")
    machine.wait_until(lambda: "Unerwarteter Fehler" in "\n".join(labels(machine)))
    assert machine.buttons("Nach Updates suchen")[0].isEnabled()
    assert github.restarts == 0
