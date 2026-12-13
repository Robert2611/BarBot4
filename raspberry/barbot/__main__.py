#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import argparse
import logging
import sys
import traceback
import threading
import signal
import os
from types import TracebackType
import psutil

from PyQt5 import QtWidgets
from PyQt5.QtCore import QTimer

from . import backlight
from .gui import MainWindow
from .logging_setup import setup_logging

from .logic import BarBot, Mainboard
from .logic.recipes import RecipeCollection, active_recipe_set
from .logic.config import log_directory, BarBotConfig, PortConfiguration
from .logic.communication import MainboardConnectionBluetooth
from .logic.communication import MainboardConnectionMockup


# how long the start check (--check-start) runs the GUI before it ends
START_CHECK_SEC = 5


def handle_exception_factory(exception_file_path, on_error=None):
    def handle_exception(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return
        if on_error is not None:
            on_error()
        logging.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))
        with open(exception_file_path, 'a', encoding="utf-8") as f:
            traceback_lines = traceback.format_exception(exc_type, exc_value, exc_traceback)
            f.write("\n".join(traceback_lines))
            f.write('\n')
            f.write(str(psutil.virtual_memory()))
    return handle_exception

def create_barbot(is_demo):
    ports = PortConfiguration()
    config = BarBotConfig()
    mainboard = Mainboard(MainboardConnectionMockup() if is_demo else MainboardConnectionBluetooth())
    bot = BarBot(config, ports, mainboard)
    return bot

def start_statemachine(bot):
    bar_bot_thread = threading.Thread(target=bot.run)
    bar_bot_thread.start()
    return bar_bot_thread

def setup_sigint(app):
    def sigint_handler(*_):
        logging.info("SIGINT received!")
        if app is not None:
            app.quit()
    signal.signal(signal.SIGINT, sigint_handler)

def run(is_demo: bool, force_console_log: bool = False, check_start: bool = False) -> int:
    """Run the app until its window is closed; returns the exit code.

    check_start (B-046): start everything on the mockup mainboard, end after START_CHECK_SEC
    and return 1 if anything raised. An update runs it with the new version before restarting
    into it, so a version that doesn't start is never started on the touchscreen."""
    _, exception_file_path = setup_logging(log_directory, force_console=force_console_log)
    logging.info("<<<<<<BarBot started%s>>>>>>", " (start check)" if check_start else "")
    logging.info("--------------------------")
    errors = []
    if check_start:
        is_demo = True

    def on_error():
        errors.append(True)
    sys.excepthook = handle_exception_factory(exception_file_path, on_error)

    def thread_exception(args):
        on_error()
        logging.error("Uncaught exception in %s", args.thread.name if args.thread else "a thread",
                      exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = thread_exception

    bot = create_barbot(is_demo)
    bar_bot_thread = start_statemachine(bot)

    recipe_set = active_recipe_set(bot.config.recipe_set)
    recipe_collection = RecipeCollection(recipe_set.directory if recipe_set is not None else None)
    recipe_collection.load()

    if not is_demo:
        backlight.apply_brightness(bot.config.screen_brightness)

    app = QtWidgets.QApplication(sys.argv)
    setup_sigint(app)
    form = MainWindow(bot, recipe_collection)
    form.show()
    timer = QTimer()
    timer.start(500)
    timer.timeout.connect(lambda: None)
    if check_start:
        QTimer.singleShot(int(START_CHECK_SEC * 1000), app.quit)
    app.exec_()
    bot.abort()
    bar_bot_thread.join()

    logging.info("-------------------------")
    logging.info(">>>>>>BarBot closed<<<<<<")
    return 1 if errors else 0

def main():
    parser = argparse.ArgumentParser(description="BarBot")
    parser.add_argument('--demo', action='store_true', help='Run in demo mode')
    parser.add_argument(
        '--log', action='store_true',
        help='Log to stdout even when it is not a terminal (it always does on a terminal)'
    )
    parser.add_argument(
        '--check-start', action='store_true',
        help='Start on the mockup mainboard, end after a few seconds, exit code 1 on an error'
    )
    args = parser.parse_args()

    # the console script's name picks the demo mode
    is_demo = args.demo or 'barbot-demo' in os.path.basename(sys.argv[0])

    return run(is_demo=is_demo, force_console_log=args.log, check_start=args.check_start)

if __name__ == "__main__":
    sys.exit(main())
