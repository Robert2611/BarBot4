# pylint: disable=missing-module-docstring, missing-class-docstring, missing-function-docstring
import io
import logging

import pytest

from barbot.logging_setup import (
    ColorFormatter,
    LEVEL_COLORS,
    RESET,
    is_terminal,
    setup_logging,
    use_color,
)


class FakeTerminal(io.StringIO):
    def isatty(self) -> bool:
        return True


class ClosedStream(io.StringIO):
    def isatty(self) -> bool:
        raise ValueError("I/O operation on closed file")


@pytest.fixture(autouse=True)
def restore_root_logger():
    """setup_logging() replaces the root logger's handlers, pytest's included."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    for handler in handlers:
        root.addHandler(handler)
    root.setLevel(level)


def stream_handlers():
    return [h for h in logging.getLogger().handlers
            if type(h) is logging.StreamHandler]  # pylint: disable=unidiomatic-typecheck


def test_is_terminal():
    assert is_terminal(FakeTerminal())
    assert not is_terminal(io.StringIO())
    assert not is_terminal(None)  # pythonw / no console: sys.stdout is None
    assert not is_terminal(ClosedStream())
    assert not is_terminal(object())  # no isatty at all


def test_use_color_respects_no_color(monkeypatch):
    monkeypatch.delenv('NO_COLOR', raising=False)
    assert use_color(FakeTerminal())
    assert not use_color(io.StringIO())
    monkeypatch.setenv('NO_COLOR', '1')
    assert not use_color(FakeTerminal())


def test_always_logs_to_file(tmp_path):
    stream = io.StringIO()
    log_file, exception_file = setup_logging(str(tmp_path), stream=stream)
    logging.debug("to the file")
    for handler in logging.getLogger().handlers:
        handler.flush()
    with open(log_file, encoding='utf-8') as f:
        assert "DEBUG\tto the file" in f.read()
    assert exception_file.startswith(str(tmp_path))
    assert stream.getvalue() == ""  # not a terminal: no console output
    assert stream_handlers() == []


def test_logs_in_color_to_a_terminal(tmp_path, monkeypatch):
    monkeypatch.delenv('NO_COLOR', raising=False)
    terminal = FakeTerminal()
    setup_logging(str(tmp_path), stream=terminal)
    logging.warning("careful")
    logging.info("plain")
    lines = terminal.getvalue().splitlines()
    assert lines[0].startswith(LEVEL_COLORS[logging.WARNING]) and lines[0].endswith(RESET)
    assert "WARNING\tcareful" in lines[0]
    assert "\x1b" not in lines[1]  # info keeps the terminal's default color


def test_no_color_terminal_logs_plain(tmp_path, monkeypatch):
    monkeypatch.setenv('NO_COLOR', '1')
    terminal = FakeTerminal()
    setup_logging(str(tmp_path), stream=terminal)
    logging.error("bad")
    assert "ERROR\tbad" in terminal.getvalue()
    assert "\x1b" not in terminal.getvalue()


def test_force_console_logs_plain_to_a_pipe(tmp_path):
    pipe = io.StringIO()
    setup_logging(str(tmp_path), force_console=True, stream=pipe)
    logging.error("piped")
    assert "ERROR\tpiped" in pipe.getvalue()
    assert "\x1b" not in pipe.getvalue()


def test_force_console_without_stdout(tmp_path, monkeypatch):
    monkeypatch.setattr('sys.stdout', None)
    setup_logging(str(tmp_path), force_console=True)
    assert stream_handlers() == []


def test_setup_twice_replaces_handlers(tmp_path):
    setup_logging(str(tmp_path), stream=FakeTerminal())
    setup_logging(str(tmp_path), stream=FakeTerminal())
    root = logging.getLogger()
    assert len(root.handlers) == 2  # one file, one terminal


def test_color_formatter_unknown_level():
    record = logging.LogRecord('x', 25, __file__, 1, "custom", None, None)
    assert "\x1b" not in ColorFormatter('%(message)s').format(record)
