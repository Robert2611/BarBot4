"""State machine states for BarBot"""

__all__ = [
    "BarBotState",
    "ConnectingState",
    "SearchingState",
    "StartupState",
    "IdleState",
    "MixingState",
    "CrushingState",
    "StrawState",
    "CleaningCycleState",
    "SingleIngredientState",
    "PrimingState",
    "FirmwareUpdateState",
]


import time
import logging
from abc import ABC
from typing import List, Optional, Type


from barbot.logic.config.barbot_config import BarBotConfig, stirring_seconds
from barbot.logic.config.ingredients import IngredientType
from barbot.logic.config.port_config import PortConfiguration
from barbot.logic.recipes.recipe import RecipeItem
from barbot.logic.core.barbot_context import BarBotContext
from barbot.logic.core.common import UserInputType, UserMessageType, UserNoticeType
from barbot.logic.core.lighting import (
    CRUSHING_COLOR, LightSituation, RGB, platform_mode, show_lights, show_step_lights, strip_color, strip_mode,
)

from ..communication import (
    BoardType,
    Command,
    ResponseTypes,
    PlatformLEDMode,
    ErrorType as CommError,
    Mainboard,
    CommunicationResult,
    FirmwareVersion,
)

MIN_IDLE_TIME_SEC = 0.1
# pause between reads while nothing can be read (connection lost), so waiting
# loops don't spin the bot thread
NOTHING_READ_PAUSE_SEC = 0.1
# after a firmware update: how long the board takes to restart before the Pi
# connects again, and how long the Pi keeps trying until the board, done with
# homing, answers. The board rolls back to its old firmware when no command
# arrives within 180 s (FirmwareUpdate::CONFIRM_TIMEOUT_MS), so stay below that.
FIRMWARE_RESTART_WAIT_SEC = 2
FIRMWARE_RECONNECT_TIMEOUT_SEC = 120
FIRMWARE_RECONNECT_PAUSE_SEC = 1
# Pumpen füllen (B-060): how much each pump draws into the glass. A glass holds about 300 ml
PRIMING_ML = 20


class BarBotState(ABC):
    """Abstract base class for state handlers"""

    def __init__(
        self,
        config: BarBotConfig,
        ports: PortConfiguration,
        mainboard: Mainboard,
        context: BarBotContext,
    ):
        self._mainboard = mainboard
        self._config = config
        self._ports = ports
        self._context = context

    def update(self) -> Optional[Type["BarBotState"]]:
        """Execute the state's logic and return the next state or None to stay"""
        # make sure to not block too long
        time.sleep(0.1)

    def on_enter(self):
        """Actions to perform when entering the state"""

    def on_exit(self):
        """Actions to perform when exiting the state"""

    def _read_or_pause(self):
        """Read one message while waiting; if nothing could be read (connection
        lost), pause briefly instead of trying again at once"""
        if self._mainboard.read_message().message_type == ResponseTypes.COMM_ERROR:
            time.sleep(NOTHING_READ_PAUSE_SEC)

    def _wait_for_user_input(self):
        """Reset the user input and wait until set_user_input() was called or mixing was aborted."""
        self._context.reset_user_input()
        logging.debug("Wait for user input")
        while (
            not self._context.should_abort_mixing
            and self._context.user_input == UserInputType.UNDEFINED
        ):
            self._read_or_pause()
        if self._context.should_abort_mixing:
            logging.warning("Waiting aborted")
            return False
        # else
        logging.debug("User answered: %s", self._context.user_input.name)
        return True

    # how much of the drink is done, in percent, for the strip's PROGRESS
    # mode (B-056); None outside of mixing a drink
    _step_progress: Optional[int] = None

    def _show_step(self, situation: LightSituation, color: Optional[RGB] = None):
        """The strip lights of a step while mixing (B-056)"""
        show_step_lights(self._config, self._mainboard, situation, color, self._step_progress)

    def _show_error(self):
        """Pulse red where it went wrong: the platform is still at the pump or
        station of the step that failed (B-056)"""
        show_step_lights(self._config, self._mainboard, LightSituation.ERROR)

    def _has_glas(self):
        result = self._mainboard.get(Command.HAS_GLAS)
        return result.was_successful and result.return_parameters[0] == "1"

    def _wait_for_glass(self) -> bool:
        """Wait for glass to be placed"""
        # Check if glas is already present
        if self._has_glas():
            return True

        self._context.message = UserMessageType.PLACE_GLAS
        self._context.reset_user_input()
        show_lights(self._config, self._mainboard, LightSituation.PLACE_GLASS)

        # Wait until glas is present or user input is given
        success = False
        while not self._context.should_abort_mixing:
            if self._has_glas():
                success = True
                break
            if self._context.user_input != UserInputType.UNDEFINED:
                break
            self._read_or_pause()

        # Clear message and reset user input
        self._context.reset_user_input()
        self._context.remove_message()

        return success

    def _draft_one(self, item: RecipeItem) -> bool:
        """Draft a single ingredient.
        :param item: The recipe item to be draft"""
        # user aborted
        if self._context.should_abort_mixing:
            return False
        if item.ingredient.type == IngredientType.STIRR:
            logging.info("Start stirring")
            self._show_step(LightSituation.STIRRING, strip_color(item.ingredient.color))
            self._mainboard.do(Command.MIX, stirring_seconds(self._config.stirring_time))
            return True
        if item.ingredient.type == IngredientType.SUGAR:
            # take sugar per unit from config
            weight = int(item.amount * self._config.sugar_per_unit)
            logging.info("Start adding %i g of '%s'", weight, item.ingredient.name)
        else:
            # cl to g
            weight = int(item.amount * item.ingredient.density * 10)
            port = self._ports.port_of_ingredient(item.ingredient)
            logging.info(
                "Start adding %i g of '%s' at port %i",
                weight,
                item.ingredient.name,
                port,
            )
        color = strip_color(item.ingredient.color)
        while True:
            if item.ingredient.type == IngredientType.SUGAR:
                self._show_step(LightSituation.SUGAR, color)
                result = self._mainboard.do(Command.SUGAR, weight)
            else:
                self._show_step(LightSituation.MIXING, color)
                result = self._set_pump_power(item.ingredient)
                if not result.was_successful:
                    self._show_error()
                    self._context.message = UserMessageType.UNKNOWN_ERROR
                    self._wait_for_user_input()
                    self._context.remove_message()
                    return False
                result = self._mainboard.do(Command.DRAFT, port, weight)
            # user aborted
            if self._context.should_abort_mixing:
                return False
            if result.was_successful is True:
                # drafting successful
                return True
            logging.error("Error while drafting: '%s'", result.error.name)
            self._show_error()
            if result.error == CommError.INGREDIENT_EMPTY:
                # ingredient is empty
                # safe how much is left to draft
                if len(result.return_parameters) > 0:
                    weight = int(result.return_parameters[0])
                else:
                    weight = 0
                    logging.warning("No remaining weight received")
                self._context.message = UserMessageType.INGREDIENT_EMPTY
                # wait for user input
                if not self._wait_for_user_input():
                    return False
                # remove the message
                self._context.remove_message()
                if self._context.user_input != UserInputType.YES:
                    return False
                # repeat the loop

            elif result.error == CommError.GLAS_REMOVED:
                logging.warning("Glas was removed while drafting")
                self._context.message = UserMessageType.GLAS_REMOVED_WHILE_DRAFTING
                self._wait_for_user_input()
                self._context.remove_message()
                return False

            else:
                logging.warning("Unexpected error code")
                self._context.message = UserMessageType.UNKNOWN_ERROR
                self._wait_for_user_input()
                self._context.remove_message()
                return False

    def _set_pump_power(self, ingredient) -> CommunicationResult:
        """Set the pump power for an ingredient: syrup gets its own"""
        power = self._config.pump_power_sirup if ingredient.type == IngredientType.SIRUP \
            else self._config.pump_power
        return self._mainboard.set(Command.SET_PUMP_POWER, power)

    def _delay_and_keep_communicating(self, seconds):
        """Delay the state machine but keep checking the idle state to handle the communication"""
        start_time = time.time()
        while time.time() - start_time < seconds:
            time_at_send = time.time()
            self._mainboard.get(Command.IS_IDLE)
            self._mainboard.read_message()
            time_diff = time.time() - time_at_send
            if time_diff < MIN_IDLE_TIME_SEC:
                time.sleep(MIN_IDLE_TIME_SEC - time_diff)

    def _add_ice_once(self, ice_to_add: int) -> Optional[int]:
        """Add ice using the crusher, return True if successful, False if aborted"""
        self._show_step(LightSituation.CRUSHING, CRUSHING_COLOR)
        result = self._mainboard.do(Command.CRUSH, ice_to_add)

        if result.was_successful:
            return 0

        return self._get_remaining_ice_amount(result)

    def _get_remaining_ice_amount(self, result) -> Optional[int]:
        """Handle errors from ice adding, return remaining ice to add or None if aborted"""
        self._show_error()
        ice_to_add = int(result.return_parameters[0]) if result.return_parameters else 0
        message_type = UserMessageType.UNKNOWN_ERROR
        requires_user_confirmation = False

        if result.error == CommError.INGREDIENT_EMPTY:
            message_type = UserMessageType.ICE_EMPTY
            requires_user_confirmation = True
        elif result.error == CommError.GLAS_REMOVED:
            message_type = UserMessageType.GLAS_REMOVED_WHILE_DRAFTING
        elif result.error == CommError.I2C:
            message_type = UserMessageType.I2C_ERROR
        elif result.error == CommError.CRUSHER_COVER_OPEN:
            message_type = UserMessageType.CRUSHER_COVER_OPEN
            requires_user_confirmation = True
        elif result.error == CommError.CRUSHER_TIMEOUT:
            message_type = UserMessageType.CRUSHER_TIMEOUT
            requires_user_confirmation = True

        self._context.message = message_type

        if not self._wait_for_user_input():
            return None

        self._context.remove_message()

        if requires_user_confirmation and self._context.user_input == UserInputType.YES:
            return ice_to_add

        return None

    def _add_straw(self) -> bool:
        """Try to add a straw, return True if successful"""
        # Try to dispense straw
        result = self._mainboard.do(Command.STRAW)
        return result.was_successful

    def _ask_for_straw_retry(self) -> bool:
        """Ask user if they want to retry adding a straw, return True if they do"""
        # Show message and wait for user input
        self._context.reset_user_input()
        self._context.message = UserMessageType.STRAWS_EMPTY
        if not self._wait_for_user_input():
            # user aborted
            return False

        # remove message
        self._context.remove_message()

        # only "Erneut versuchen" tries again, "Egal" goes on without a straw
        return self._context.user_input == UserInputType.YES


class ConnectingState(BarBotState):
    """Handle connecting to BarBot"""

    def update(self) -> Optional[Type["BarBotState"]]:
        """Connect to a barbot with the mac address defined in the config"""
        if not self._config.is_mac_address_valid:
            # no valid mac address, go back to searching state
            return SearchingState

        if self._mainboard.connect(self._config.mac_address):
            # connected successfully, startup
            return StartupState

        # connection failed, wait and try again
        time.sleep(1)
        return None


class SearchingState(BarBotState):
    """Handle searching for BarBot"""

    def update(self) -> Optional[Type["BarBotState"]]:
        """Search for a barbot in range, save its mac address and connect to it if one is found."""
        search_result = self._mainboard.find_bar_bot()
        if search_result:
            # found a barbot, save its mac address and go to connecting state
            self._config.mac_address = search_result
            self._config.save()
            return ConnectingState

        # no barbot found, wait and try again
        time.sleep(1)
        return None


class StartupState(BarBotState):
    """Handle BarBot startup"""

    def _parse_connected_boards(self, bit_values) -> List[BoardType]:
        """Parse bit values of the connected boards to list of enum"""
        boards = int(bit_values) if bit_values is not None else 0
        # convert bit field to list of enum values
        return [b for b in BoardType if boards & 1 << b.value]

    def _update_connected_boards_list(self):
        result = self._mainboard.get(Command.GET_CONNECTED_BOARDS)
        if result.was_successful and len(result.return_parameters) > 0:
            self._context.connected_boards = self._parse_connected_boards(
                result.return_parameters[0]
            )

    def update(self) -> Optional[Type["BarBotState"]]:
        """Startup the barbot by setting values from the config to the mainboard"""
        if not self._mainboard.is_connected:
            # connection lost, go back to connecting state
            return ConnectingState

        # wait for a status message
        if self._mainboard.read_message().message_type != ResponseTypes.STATUS:
            # no status message yet, try again later
            time.sleep(1)
            return None

        # The board sends heartbeats while homing too, but ignores every command
        # until homing has finished. Connecting then got no firmware version
        # (B-043), and the settings below would be lost: ask until it answers.
        if not self._mainboard.firmware_version_answered:
            self._mainboard.read_firmware_version()
            if not self._mainboard.firmware_version_answered:
                time.sleep(1)
                return None

        # check all boards that should be connected and warn if they are not
        self._update_connected_boards_list()

        # Check each board and show appropriate messages
        board_checks = [
            (BoardType.BALANCE, UserMessageType.BOARD_NOT_CONNECTED_BALANCE),
            (
                BoardType.MIXER,
                UserMessageType.BOARD_NOT_CONNECTED_MIXER,
                self._config.stirrer_connected,
            ),
            (
                BoardType.STRAW,
                UserMessageType.BOARD_NOT_CONNECTED_STRAW,
                self._config.straw_dispenser_connected,
            ),
            (
                BoardType.CRUSHER,
                UserMessageType.BOARD_NOT_CONNECTED_CRUSHER,
                self._config.ice_crusher_connected,
            ),
            (
                BoardType.SUGAR,
                UserMessageType.BOARD_NOT_CONNECTED_SUGAR,
                self._config.sugar_dispenser_connected,
            ),
        ]

        for check in board_checks:
            board_type, message_type = check[0], check[1]
            should_check = check[2] if len(check) > 2 else True

            if should_check and board_type not in self._context.connected_boards:
                self._context.message = message_type
                user_confirmed = self._wait_for_user_input()
                self._context.remove_message()
                # give user time to see that the click was registered
                time.sleep(0.5)
                if not user_confirmed:
                    # User aborted, go back to idle
                    return IdleState
                # continue to next board check or IdleState

        self._context.remove_message()

        # Configure mainboard with config values
        self._mainboard.set(Command.SET_LED, strip_mode(self._config, self._mainboard, LightSituation.IDLE).value)
        self._mainboard.set(Command.SET_SPEED, self._config.max_speed)
        self._mainboard.set(Command.SET_ACCEL, self._config.max_accel)
        self._mainboard.set(Command.SET_PUMP_POWER, self._config.pump_power)
        self._mainboard.set(
            Command.SET_BALANCE_CALIBRATION, int(self._config.balance_calibration)
        )
        self._mainboard.set(Command.SET_BALANCE_OFFSET, int(self._config.balance_offset))

        return IdleState


class IdleState(BarBotState):
    """Handle idle state"""

    # when a light preview ends, by the state machine's clock
    _light_preview_end: Optional[float] = None

    def on_enter(self):
        """Actions to perform when entering idle state"""
        self._context.abort_mixing = False
        self._context.remove_message()
        # reset current values
        self._context.current_mixing_options = None
        self._context.current_recipe_item = None
        show_lights(self._config, self._mainboard, LightSituation.IDLE)
        self._light_preview_end = None
        self._context.light_preview_sec = None
        # move to where zero should be, if no motor steps were skipped
        self._mainboard.do(Command.MOVE, 0)
        self._mainboard.do(Command.HOME)

        # reset abort mixing flag
        self._context.should_abort_mixing = False

    def update(self) -> Optional[Type["BarBotState"]]:
        """Perform idle task"""
        start_time = time.time()

        if self._mainboard.supports_is_idle_command:
            result = self._mainboard.get(Command.IS_IDLE)
            if result.was_successful and len(result.return_parameters) == 1:
                if result.return_parameters[0] != "1":
                    logging.warning("'IsIdle' returned false")
            else:
                logging.warning("'IsIdle' command failed")
        else:
            self._mainboard.read_message()

        if not self._mainboard.is_connected:
            # connection lost, go back to connecting state
            return ConnectingState

        idle_task = self._context.get_next_idle_task()
        if idle_task is not None:
            idle_task.execute(self._mainboard)

        self._end_light_preview()

        # ensure minimum idle time
        time_diff = time.time() - start_time
        if time_diff < MIN_IDLE_TIME_SEC:
            time.sleep(MIN_IDLE_TIME_SEC - time_diff)

        # stay in idle
        return None


    def _end_light_preview(self):
        """Show the idle lights again once a preview (B-055) has run its time"""
        preview_sec = self._context.light_preview_sec
        if preview_sec is not None:
            self._context.light_preview_sec = None
            self._light_preview_end = time.time() + preview_sec
        if self._light_preview_end is not None and time.time() >= self._light_preview_end:
            self._light_preview_end = None
            show_lights(self._config, self._mainboard, LightSituation.IDLE)


class MixingState(BarBotState):
    """Handle mixing state"""

    def _finish_mixing(self):
        """Handle mixing completion"""
        self._context.message = UserMessageType.MIXING_DONE_REMOVE_GLAS
        show_lights(self._config, self._mainboard, LightSituation.DONE)

        self._delay_and_keep_communicating(4)
        self._mainboard.set(
            Command.PLATFORM_LED,
            platform_mode(self._config, self._mainboard, LightSituation.IDLE).value)

        self._context.parties.current_party.add_order(
            self._context.current_mixing_options.recipe
        )
        self._context.remove_message()

        if self._context.on_mixing_finished is not None:
            self._context.on_mixing_finished(
                self._context.current_mixing_options.recipe
            )

    def update(self) -> Optional[Type["BarBotState"]]:
        """Perform mixing process with the current recipe"""
        progress = 0
        self._context.mixing_progress = progress
        options = self._context.current_mixing_options
        steps = len(options.recipe.items) + int(bool(options.add_ice)) + int(bool(options.add_straw))

        # Wait for glass
        if not self._wait_for_glass():
            # user aborted
            return IdleState

        self._mainboard.set(Command.PLATFORM_LED, PlatformLEDMode.ROTATE.value)
        self._delay_and_keep_communicating(1)
        show_lights(self._config, self._mainboard, LightSituation.MIXING)
        self._context.reset_user_input()

        # Process each recipe item
        # an ingredient the user gave up on (empty, glass removed, an error)
        # stops the cocktail: no ice, no straw, not counted as made
        stopped = False
        for item in self._context.current_mixing_options.recipe.items:
            if self._context.should_abort_mixing:
                break

            self._context.current_recipe_item = item
            self._step_progress = progress * 100 // max(steps, 1)
            if not self._draft_one(item):
                stopped = True
                break

            progress += 1
            self._context.mixing_progress = progress

        # Add ice if requested
        if (
            self._context.current_mixing_options.add_ice
            and not self._context.should_abort_mixing
            and not stopped
        ):
            ice_to_add = self._config.ice_amount
            self._step_progress = progress * 100 // max(steps, 1)
            while True:
                if self._context.should_abort_mixing:
                    break
                ice_to_add_result = self._add_ice_once(ice_to_add)
                if ice_to_add_result is None:
                    break  # user aborted
                if ice_to_add_result == 0:
                    break  # ice added completely
                ice_to_add = ice_to_add_result
                # try again
            progress += 1
            self._context.mixing_progress = progress

        # Move to start position
        self._mainboard.do(Command.MOVE, 0)

        # Add straw if requested
        if (
            self._context.current_mixing_options.add_straw
            and not self._context.should_abort_mixing
            and not stopped
        ):
            while True:
                if self._context.should_abort_mixing:
                    break
                was_successful = self._add_straw()
                if was_successful:
                    break
                if not self._ask_for_straw_retry():
                    break
                # else try again
            progress += 1
            self._context.mixing_progress = progress

        # Mixing complete only if not aborted or stopped
        if not self._context.should_abort_mixing and not stopped:
            self._finish_mixing()

        return IdleState


class CrushingState(BarBotState):
    """Handle ice crushing state"""

    def __init__(self, config, ports, mainboard, context):
        super().__init__(config, ports, mainboard, context)
        self._ice_to_add = 0

    def on_enter(self):
        self._ice_to_add = self._config.ice_amount

    def update(self) -> Optional[Type["BarBotState"]]:
        """Perform the crushing of ice"""
        if self._context.should_abort_mixing:
            return IdleState
        if not self._wait_for_glass():
            return IdleState
        ice_to_add_result = self._add_ice_once(self._ice_to_add)
        if ice_to_add_result is None:
            # user aborted
            return IdleState
        if ice_to_add_result == 0:
            # ice added completely
            return IdleState
        self._ice_to_add = ice_to_add_result

        # try again
        return None


class StrawState(BarBotState):
    """Handle straw dispensing state"""

    def update(self) -> Optional[Type["BarBotState"]]:
        """Try dispensing straw until it works or user aborts"""
        if not self._wait_for_glass():
            return IdleState
        was_successful = self._add_straw()
        if was_successful:
            return IdleState
        if not self._ask_for_straw_retry():
            return IdleState
        # try again
        return None


class CleaningCycleState(BarBotState):
    """Handle cleaning cycle state"""

    def update(self) -> Optional[Type["BarBotState"]]:
        """Perform cleaning cycle"""
        # ask user if the cleanig adapter is there
        self._context.message = UserMessageType.CLEANING_ADAPTER
        self._context.reset_user_input()

        if not self._wait_for_user_input():
            # user aborted
            return IdleState

        if self._context.user_input != UserInputType.YES:
            # user did not confirm cleaning adapter is present
            return IdleState

        self._context.remove_message()

        # perform cleaning for each pump that needs it
        for pump_index in self._context.pumps_to_clean:
            if self._context.should_abort_mixing:
                return IdleState
            self._mainboard.do(Command.CLEAN, pump_index, self._config.cleaning_time)

        return IdleState


class SingleIngredientState(BarBotState):
    """Handle single ingredient dispensing state"""

    def update(self) -> Optional[Type["BarBotState"]]:
        """Add a single ingredient"""
        if self._wait_for_glass():
            self._draft_one(self._context.current_recipe_item)

        # done, go back to idle
        return IdleState


class PrimingState(BarBotState):
    """Pumpen füllen (B-060): each port draws PRIMING_ML into the glass, one after the
    other. A port where nothing arrives (the board answers INGREDIENT_EMPTY) is marked and
    the next one follows, without asking: finding those is what priming is for."""

    def update(self) -> Optional[Type["BarBotState"]]:
        """Prime the ports in pumps_to_prime and record each result"""
        results = self._context.priming_results
        results.clear()
        if not self._wait_for_glass():
            return IdleState
        for port in self._context.pumps_to_prime:
            if self._context.should_abort_mixing:
                break
            ingredient = self._ports.ingredient_at_port(port)
            if ingredient is None:
                continue
            self._show_step(LightSituation.MIXING, strip_color(ingredient.color))
            if not self._set_pump_power(ingredient).was_successful:
                self._report_error(UserMessageType.UNKNOWN_ERROR)
                break
            weight = int(PRIMING_ML * ingredient.density)
            logging.info("Priming port %i with %i g of '%s'", port, weight, ingredient.name)
            result = self._mainboard.do(Command.DRAFT, port, weight)
            if self._context.should_abort_mixing:
                break
            if result.was_successful:
                results[port] = True
            elif result.error == CommError.INGREDIENT_EMPTY:
                logging.warning("Nothing arrived from port %i", port)
                results[port] = False
            else:
                logging.error("Error while priming: '%s'", result.error)
                self._report_error(UserMessageType.GLAS_REMOVED_WHILE_DRAFTING
                                 if result.error == CommError.GLAS_REMOVED
                                 else UserMessageType.UNKNOWN_ERROR)
                break
        # IdleState brings the glass back to the front
        return IdleState

    def _report_error(self, message: UserMessageType):
        self._show_error()
        self._context.message = message
        self._wait_for_user_input()
        self._context.remove_message()


class FirmwareUpdateState(BarBotState):
    """Install a new mainboard firmware over Bluetooth (B-038).

    Sends the image, waits while the board restarts into it, connects again and
    asks for the version until the board answers: its first command after
    homing confirms the new image, without one the board goes back to the old
    firmware. The progress (percent of the image sent) goes to mixing_progress;
    at 100 % the board checks the image and restarts, which the screen says.
    """

    def update(self) -> Optional[Type["BarBotState"]]:
        """Run the whole update, then tell the user how it went: a note when it
        worked, a message to confirm when it didn't"""
        firmware = self._context.firmware_to_install
        self._context.firmware_to_install = None
        self._context.mixing_progress = 0
        if self._install(firmware):
            self._context.notify(UserNoticeType.FIRMWARE_UPDATE_DONE)
            # the board restarted: send the settings again
            return StartupState
        self._context.message = UserMessageType.FIRMWARE_UPDATE_FAILED
        self._wait_for_user_input()
        self._context.remove_message()
        if not self._mainboard.is_connected:
            return ConnectingState
        return IdleState

    def _install(self, firmware) -> bool:
        """Send the image and check the version afterwards"""
        try:
            image = firmware.path.read_bytes()
        except (AttributeError, OSError):
            logging.exception("Firmware image can't be read")
            return False
        logging.info("Updating the mainboard firmware from %s to %s (%i bytes)",
                     self._mainboard.firmware_version, firmware.firmware_version or "unknown version", len(image))

        def on_progress(sent: int, total: int):
            self._context.mixing_progress = sent * 100 // total

        result = self._mainboard.update_firmware(image, on_progress)
        if not result.was_successful:
            logging.error("Firmware update failed: %s %s", result.error.name, " ".join(result.return_parameters))
            return False
        # the board restarts into the new firmware
        self._mainboard.disconnect()
        time.sleep(FIRMWARE_RESTART_WAIT_SEC)
        if not self._reconnect():
            logging.error("Mainboard did not answer after the firmware update")
            return False
        version = str(self._mainboard.firmware_version)
        if firmware.firmware_version is not None and version != firmware.firmware_version:
            logging.error("Mainboard reports %s after the update, expected %s", version, firmware.firmware_version)
            return False
        logging.info("Mainboard firmware is now %s", version)
        return True

    def _reconnect(self) -> bool:
        """Connect again and ask for the version until the board answers"""
        deadline = time.time() + FIRMWARE_RECONNECT_TIMEOUT_SEC
        while time.time() < deadline:
            if self._mainboard.is_connected:
                if self._mainboard.read_firmware_version():
                    return True
            elif self._mainboard.connect(self._config.mac_address):
                if self._mainboard.firmware_version != FirmwareVersion(0, 0, 0):
                    return True
            time.sleep(FIRMWARE_RECONNECT_PAUSE_SEC)
        return False
