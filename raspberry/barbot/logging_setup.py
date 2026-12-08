"""Logging for the BarBot app: always to a file, and to the terminal when one is attached."""
import logging
import os
import sys
from datetime import datetime
from typing import Optional, TextIO

LOG_FORMAT = '%(asctime)s %(levelname)s\t%(message)s'

# ANSI colors per level, for the terminal only (the log file stays plain text)
LEVEL_COLORS = {
    logging.DEBUG: '\x1b[2m',        # dim
    logging.INFO: '',                # terminal default
    logging.WARNING: '\x1b[33m',     # yellow
    logging.ERROR: '\x1b[31m',       # red
    logging.CRITICAL: '\x1b[1;31m',  # bold red
}
RESET = '\x1b[0m'


class ColorFormatter(logging.Formatter):
    """Formats a record like `LOG_FORMAT` and colors the whole line by its level."""

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        color = LEVEL_COLORS.get(record.levelno, '')
        return f"{color}{text}{RESET}" if color else text


def is_terminal(stream: Optional[TextIO]) -> bool:
    """Whether the stream is an interactive terminal (False when the app runs from autostart or is piped)."""
    if stream is None:
        return False
    try:
        return stream.isatty()
    except (AttributeError, ValueError):  # no isatty, or the stream is closed
        return False


def use_color(stream: Optional[TextIO]) -> bool:
    """Color for a terminal, unless the user opted out with NO_COLOR (https://no-color.org)."""
    return is_terminal(stream) and not os.environ.get('NO_COLOR')


def setup_logging(
    log_directory: str,
    force_console: bool = False,
    stream: Optional[TextIO] = None
) -> tuple[str, str]:
    """Log to a new file in `log_directory`, and to `stream` (stdout) when it is a terminal or `force_console` is set.

    Returns the paths of the log file and of the file uncaught exceptions are written to.
    """
    if stream is None:
        stream = sys.stdout
    now = datetime.now()
    exception_file_path = os.path.join(log_directory, now.strftime("#Exception %Y-%m-%d %H-%M-%S.txt"))
    log_file_path = os.path.join(log_directory, now.strftime("BarBot %Y-%m-%d %H-%M-%S.log"))

    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
    root.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_file_path, mode='w', encoding='utf-8')
    file_handler.setFormatter(logging.Formatter(LOG_FORMAT))
    root.addHandler(file_handler)

    if stream is not None and (force_console or is_terminal(stream)):
        console_handler = logging.StreamHandler(stream)
        formatter = ColorFormatter(LOG_FORMAT) if use_color(stream) else logging.Formatter(LOG_FORMAT)
        console_handler.setFormatter(formatter)
        root.addHandler(console_handler)

    return log_file_path, exception_file_path
