"""The start check (B-046 step 4): `barbot --check-start` starts the whole app on the mockup
mainboard, ends by itself and reports an error with its exit code. An update runs it with the
new version before restarting into it. Here it runs in the test's process: the QApplication
is the test's, and logging and SIGINT are left alone."""
# pylint: disable=missing-function-docstring
import sys
import threading
from types import SimpleNamespace

import pytest
from PyQt5 import QtWidgets

import barbot.__main__ as app_main
from barbot.logic.communication import MainboardConnectionMockup


@pytest.fixture(name="windows")
def fixture_windows(qtbot, monkeypatch, tmp_path):
    """Run app_main.run() in the test's QApplication; returns the main windows it opened"""
    windows = []
    monkeypatch.setattr(app_main, "START_CHECK_SEC", 0.5)
    monkeypatch.setattr(app_main, "setup_logging", lambda *a, **k: (None, str(tmp_path / "exception.txt")))
    monkeypatch.setattr(app_main, "setup_sigint", lambda app: None)
    monkeypatch.setattr(app_main, "QtWidgets", SimpleNamespace(QApplication=lambda argv: QtWidgets.QApplication.instance()))
    # run() replaces both hooks: monkeypatch puts them back
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)

    class RecordedWindow(app_main.MainWindow):
        def __init__(self, *args):
            super().__init__(*args)
            windows.append(self)
    monkeypatch.setattr(app_main, "MainWindow", RecordedWindow)
    yield windows
    for window in windows:
        window.close()
        window.deleteLater()
    qtbot.wait(10)


def test_the_start_check_ends_by_itself(windows, monkeypatch):
    created = []
    original = app_main.create_barbot

    def create_barbot(is_demo):
        created.append(is_demo)
        return original(is_demo)
    monkeypatch.setattr(app_main, "create_barbot", create_barbot)
    assert app_main.run(is_demo=False, check_start=True) == 0
    assert created == [True]  # never the real mainboard
    assert len(windows) == 1


def test_an_error_in_a_thread_fails_the_start_check(windows, monkeypatch):
    def broken_statemachine(bot):
        def fail():
            raise RuntimeError("the new version is broken")
        thread = threading.Thread(target=fail, name="BarBot")
        thread.start()
        return thread
    monkeypatch.setattr(app_main, "start_statemachine", broken_statemachine)
    assert app_main.run(is_demo=True, check_start=True) == 1
    assert windows


def test_an_uncaught_exception_is_written_and_reported(tmp_path):
    errors = []
    path = tmp_path / "exception.txt"
    hook = app_main.handle_exception_factory(str(path), lambda: errors.append(True))
    try:
        raise ValueError("broken")
    except ValueError:
        hook(*sys.exc_info())
    assert errors == [True]
    assert "ValueError: broken" in path.read_text(encoding="utf-8")


def test_the_mockup_is_used_in_demo_mode():
    bot = app_main.create_barbot(True)
    assert isinstance(bot._mainboard._connection, MainboardConnectionMockup)  # pylint: disable=protected-access
