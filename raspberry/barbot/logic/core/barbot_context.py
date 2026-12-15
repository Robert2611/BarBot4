import logging
from typing import Callable, Optional
from .idle_task import IdleTask
from .common import MixingOptions, UserInputType, UserMessageType, UserNoticeType
from ..recipes.party import PartyCollection
from ..recipes.recipe import Recipe, RecipeItem
from ...firmware import BundledFirmware


class BarBotContext:
    """The main class containing the statemachine of the barbot"""

    def __init__(self):
        self.should_stop_statemachine = False
        self.should_abort_mixing = False
        self.user_input: UserInputType = UserInputType.UNDEFINED
        self.weight_timeout = 1
        self.weight = None
        self.pumps_to_clean = []
        # Pumpen füllen (B-060): the ports to prime, and per port whether the balance saw
        # the liquid arrive (False: the board found nothing, INGREDIENT_EMPTY)
        self.pumps_to_prime: list[int] = []
        self.priming_results: dict[int, bool] = {}
        self.connected_boards = []
        self._message: UserMessageType = None
        self._progress = 0
        self.idle_tasks: list[IdleTask] = []
        self.current_mixing_options: MixingOptions = None
        self.current_recipe_item: RecipeItem = None
        self.parties = PartyCollection()
        self.state_changed: bool = False
        self.should_reconnect: bool = True
        # the firmware FirmwareUpdateState installs
        self.firmware_to_install: Optional[BundledFirmware] = None
        # set by a light preview (B-055): IdleState shows the idle lights again
        # after this many seconds
        self.light_preview_sec: Optional[float] = None

        # callbacks
        self.on_mixing_finished: Callable[[Recipe], None] = lambda current_recipe: None
        self.on_mixing_progress_changed: Callable[[int], None] = lambda progress: None
        self.on_message_changed: Callable[[UserMessageType], None] = (
            lambda message: None
        )
        # a short note that needs no answer, shown on top of the screen
        self.on_notice: Callable[[UserNoticeType], None] = lambda message: None

    def get_next_idle_task(self) -> IdleTask:
        """Get the next idle task to be executed, or None if there is none"""
        if self.idle_tasks:
            return self.idle_tasks.pop(0)
        return None

    def reset_user_input(self):
        """Reset the user input to UserInput.UNDEFINED"""
        self.user_input = UserInputType.UNDEFINED

    @property
    def mixing_progress(self) -> int:
        """Get the current mixing progress as index of total steps
        (during a firmware update: the percentage of the image sent)"""
        return self._progress

    @mixing_progress.setter
    def mixing_progress(self, progress: int):
        """Set the current mixing progress as index of total steps"""
        self._progress = progress
        if self.on_mixing_progress_changed is not None:
            self.on_mixing_progress_changed(progress)

    def notify(self, notice: UserNoticeType):
        """Show the user a short note that needs no answer"""
        logging.debug("Show notice: %s", notice)
        self.on_notice(notice)

    def remove_message(self):
        """Remove the current user message"""
        self.message = None

    @property
    def message(self):
        """Message to the user, None if there isn't any"""
        return self._message

    @message.setter
    def message(self, message: UserMessageType):
        """Set a message to the user, or None to remove it"""
        if message is None or message == UserMessageType.NONE:
            message = UserMessageType.NONE
            logging.debug("Remove user message")
        else:
            logging.debug("Show user message: %s", message)
        self._message = message
        if self.on_message_changed is not None:
            self.on_message_changed(message)
