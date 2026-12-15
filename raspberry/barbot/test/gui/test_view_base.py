"""View.get_weight hands the weight from the bot thread to the GUI thread"""
import threading
from unittest.mock import MagicMock

from PyQt5 import sip

from barbot.gui.view.base import View


class _Bot:
    """Calls back from another thread, like the bot does"""
    def __init__(self):
        self.deliver = None

    def get_weight(self, callback):
        self.deliver = callback


def _view(qtbot, watched=True):
    bot = _Bot()
    view = View(bot, MagicMock())
    if watched:
        qtbot.addWidget(view)
    return view, bot


def test_the_weight_arrives_in_the_gui_thread(qtbot):
    view, bot = _view(qtbot)
    received = []
    view.get_weight(lambda weight: received.append((weight, threading.current_thread())))
    worker = threading.Thread(target=bot.deliver, args=(12.5,))
    worker.start()
    worker.join()
    qtbot.waitUntil(lambda: len(received) == 1)
    assert received == [(12.5, threading.main_thread())]


def test_a_weight_for_a_closed_view_is_dropped(qtbot):
    view, bot = _view(qtbot, watched=False)
    received = []
    view.get_weight(received.append)
    sip.delete(view)
    bot.deliver(3.0)
    qtbot.wait(10)
    assert received == []
