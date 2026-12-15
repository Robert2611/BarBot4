"""The Pi <-> mainboard protocol. Generated from protocol/protocol.yaml by protocol/generate.py. Do not edit.

Change protocol/protocol.yaml and run `python protocol/generate.py`.
"""
from enum import Enum
from typing import Dict, NamedTuple, Optional, Tuple

FIRMWARE_VERSION_MAJOR_FACTOR = 10000
FIRMWARE_VERSION_MINOR_FACTOR = 100
FIRMWARE_COMMIT_HEX_DIGITS = 7

# the line that stops a running Do command
ABORT = 'ABORT'

# UpdateFirmware: the board acknowledges every chunk, and ends the update
# after a pause of this long
FIRMWARE_UPDATE_CHUNK_SIZE = 448
FIRMWARE_UPDATE_TIMEOUT_MS = 3000
# bytes the board's Bluetooth stack holds unread; more are dropped
FIRMWARE_UPDATE_RECEIVE_BUFFER = 512


class Parameter(NamedTuple):
    """A command parameter and the values the firmware accepts"""
    name: str
    unit: str
    minimum: Optional[int]
    maximum: Optional[int]
    nonzero: bool
    example: int

    def accepts(self, value: int) -> bool:
        """Whether the firmware accepts this value"""
        return ((self.minimum is None or value >= self.minimum)
                and (self.maximum is None or value <= self.maximum)
                and not (self.nonzero and value == 0))


class CommandSpec(NamedTuple):
    """A command: its type (do, set, get), parameters and the first firmware that knows it"""
    name: str
    type: str
    parameters: Tuple[Parameter, ...]
    checks_parameter_count: bool
    since: Optional[Tuple[int, int, int]]


class Command:
    """The command names on the wire"""
    DELAY = 'Delay'
    DRAFT = 'Draft'
    CRUSH = 'Crush'
    SUGAR = 'Sugar'
    MIX = 'Mix'
    CLEAN = 'Clean'
    STRAW = 'Straw'
    HOME = 'Home'
    UPDATE_FIRMWARE = 'UpdateFirmware'
    MOVE = 'Move'
    PLATFORM_LED = 'PlatformLED'
    SET_SPEED = 'SetSpeed'
    SET_ACCEL = 'SetAccel'
    SET_BALANCE_CALIBRATION = 'SetBalanceCalibration'
    SET_BALANCE_OFFSET = 'SetBalanceOffset'
    SET_PUMP_POWER = 'SetPumpPower'
    SET_LED = 'SetLED'
    SET_LED_COLOR = 'SetLEDColor'
    SET_LED_PROGRESS = 'SetLEDProgress'
    IS_IDLE = 'IsIdle'
    GET_FIRMWARE_VERSION = 'GetFirmwareVersion'
    GET_FIRMWARE_COMMIT = 'GetFirmwareCommit'
    GET_WEIGHT = 'GetWeight'
    HAS_GLAS = 'HasGlas'
    GET_CONNECTED_BOARDS = 'GetConnectedBoards'


COMMANDS: Dict[str, CommandSpec] = {
    Command.DELAY: CommandSpec(
        'Delay', 'do', (
            Parameter('duration', 'ms', 1, 4999, False, 100),
        ), True, None),
    Command.DRAFT: CommandSpec(
        'Draft', 'do', (
            Parameter('port', '', 0, 11, False, 0),
            Parameter('weight', 'g', 1, 399, False, 50),
        ), True, None),
    Command.CRUSH: CommandSpec(
        'Crush', 'do', (
            Parameter('weight', 'g', 1, 399, False, 30),
        ), True, None),
    Command.SUGAR: CommandSpec(
        'Sugar', 'do', (
            Parameter('weight', 'g', 1, 399, False, 10),
        ), True, None),
    Command.MIX: CommandSpec(
        'Mix', 'do', (
            Parameter('duration', 's', 1, None, False, 3),
        ), True, None),
    Command.CLEAN: CommandSpec(
        'Clean', 'do', (
            Parameter('port', '', 0, 11, False, 0),
            Parameter('duration', 'ms', 101, 10000, False, 1000),
        ), True, None),
    Command.STRAW: CommandSpec(
        'Straw', 'do', (
        ), True, None),
    Command.HOME: CommandSpec(
        'Home', 'do', (
        ), False, None),
    Command.UPDATE_FIRMWARE: CommandSpec(
        'UpdateFirmware', 'do', (
            Parameter('size', 'bytes', 1, 1310720, False, 1152384),
        ), True, (4, 7, 0)),
    Command.MOVE: CommandSpec(
        'Move', 'do', (
            Parameter('position', 'mm', 0, 4999, False, 100),
        ), True, None),
    Command.PLATFORM_LED: CommandSpec(
        'PlatformLED', 'set', (
            Parameter('mode', '', 0, 9, False, 2),
        ), True, None),
    Command.SET_SPEED: CommandSpec(
        'SetSpeed', 'set', (
            Parameter('speed', 'mm/s', 1, 4999, False, 200),
        ), True, None),
    Command.SET_ACCEL: CommandSpec(
        'SetAccel', 'set', (
            Parameter('acceleration', 'mm/s²', 1, 4999, False, 300),
        ), True, None),
    Command.SET_BALANCE_CALIBRATION: CommandSpec(
        'SetBalanceCalibration', 'set', (
            Parameter('factor', '', None, None, True, -1040),
        ), True, None),
    Command.SET_BALANCE_OFFSET: CommandSpec(
        'SetBalanceOffset', 'set', (
            Parameter('offset', '', None, None, False, -119),
        ), True, None),
    Command.SET_PUMP_POWER: CommandSpec(
        'SetPumpPower', 'set', (
            Parameter('power', '%', 1, 100, False, 100),
        ), True, None),
    Command.SET_LED: CommandSpec(
        'SetLED', 'set', (
            Parameter('mode', '', 0, 13, False, 3),
        ), True, None),
    Command.SET_LED_COLOR: CommandSpec(
        'SetLEDColor', 'set', (
            Parameter('red', '', 0, 255, False, 255),
            Parameter('green', '', 0, 255, False, 128),
            Parameter('blue', '', 0, 255, False, 0),
        ), True, (4, 7, 0)),
    Command.SET_LED_PROGRESS: CommandSpec(
        'SetLEDProgress', 'set', (
            Parameter('progress', '%', 0, 100, False, 40),
        ), True, (4, 7, 0)),
    Command.IS_IDLE: CommandSpec(
        'IsIdle', 'get', (
        ), False, (4, 4, 0)),
    Command.GET_FIRMWARE_VERSION: CommandSpec(
        'GetFirmwareVersion', 'get', (
        ), False, None),
    Command.GET_FIRMWARE_COMMIT: CommandSpec(
        'GetFirmwareCommit', 'get', (
        ), False, (4, 7, 0)),
    Command.GET_WEIGHT: CommandSpec(
        'GetWeight', 'get', (
        ), False, None),
    Command.HAS_GLAS: CommandSpec(
        'HasGlas', 'get', (
        ), False, None),
    Command.GET_CONNECTED_BOARDS: CommandSpec(
        'GetConnectedBoards', 'get', (
        ), False, None),
}


class ErrorType(Enum):
    """Errors that may occur during operations. Codes above 100 come from the Pi itself, the others from the mainboard (BarBotState_t)"""
    NONE = 0  # No error.
    COMM_ERROR = 101  # Nothing arrived
    SEND_FAILED = 102  # The command could not be sent.
    NO_RESULT_SENT = 103  # A Get command was acknowledged without a value.
    WRONG_ANSWER = 104  # The answer was not a valid message.
    NACK_RECEIVED = 105  # The board refused the command (NAK).
    ANSWER_FOR_WRONG_COMMAND = 106  # The answer belongs to another command.
    INGREDIENT_EMPTY = 33  # ErrorIngredientEmpty: The weight stopped rising while drafting.
    BALANCE_COMMUNICATION = 34  # ErrorCommunicationToBalance: The balance board sent no data.
    I2C = 35  # ErrorI2C: An extension board did not answer on the I2C bus.
    STRAWS_EMPTY = 36  # ErrorStrawsEmpty: The straw board reported no success.
    GLAS_REMOVED = 37  # ErrorGlasRemoved: The glass was taken off the platform.
    MIXING_FAILED = 38  # ErrorMixingFailed: The mixer reported no success.
    CRUSHER_COVER_OPEN = 39  # ErrorCrusherCoverOpen: The crusher cover is open.
    CRUSHER_TIMEOUT = 40  # ErrorCrusherTimeout: Crushing took too long.
    COMMAND_ABORTED = 41  # ErrorCommandAborted: The Pi sent ABORT.
    SUGAR_DISPENSER_TIMEOUT = 42  # ErrorSugarDispenserTimeout: Dispensing sugar took too long.
    FIRMWARE_UPDATE_TIMEOUT = 43  # ErrorFirmwareUpdateTimeout: The firmware image stopped arriving.
    FIRMWARE_UPDATE_FAILED = 44  # ErrorFirmwareUpdateFailed: Writing or checking the firmware image failed.


class BoardType(Enum):
    """The extension boards, by I2C address"""
    BALANCE = 0x01  # HX711 load cell and the platform LEDs. Required.
    MIXER = 0x02  # Stirrer.
    STRAW = 0x03  # Straw dispenser.
    CRUSHER = 0x04  # Ice crusher.
    SUGAR = 0x05  # Sugar dispenser.


class LEDMode(Enum):
    """Modes of the mainboard LED strip (SetLED)"""
    OFF = 0
    CONTINOUS = 1
    BLINK = 2
    RAINBOW = 3
    POSITION_WATERFALL = 4
    DRAFT_POSITION = 5
    BREATHING = 6
    RAINBOW_SLOW = 7
    DRINK_READY = 8
    TWINKLE = 9
    COLOR_DRAFT = 10
    PROGRESS = 11
    COLOR_PULSE = 12
    ERROR_PULSE = 13


class PlatformLEDMode(Enum):
    """Modes of the platform LEDs (PlatformLED)"""
    OFF = 0
    CONTINOUS = 1
    BLINK = 2
    ROTATE = 3
    PULSING = 4
    CHASE = 5


# the first firmware that knows a mode, None for modes every firmware knows
LED_MODE_SINCE: Dict[LEDMode, Optional[Tuple[int, int, int]]] = {
    LEDMode.OFF: None,
    LEDMode.CONTINOUS: None,
    LEDMode.BLINK: None,
    LEDMode.RAINBOW: None,
    LEDMode.POSITION_WATERFALL: None,
    LEDMode.DRAFT_POSITION: None,
    LEDMode.BREATHING: (4, 7, 0),
    LEDMode.RAINBOW_SLOW: (4, 7, 0),
    LEDMode.DRINK_READY: (4, 7, 0),
    LEDMode.TWINKLE: (4, 7, 0),
    LEDMode.COLOR_DRAFT: (4, 7, 0),
    LEDMode.PROGRESS: (4, 7, 0),
    LEDMode.COLOR_PULSE: (4, 7, 0),
    LEDMode.ERROR_PULSE: (4, 7, 0),
}


# the first firmware that knows a mode, None for modes every firmware knows
PLATFORM_LED_MODE_SINCE: Dict[PlatformLEDMode, Optional[Tuple[int, int, int]]] = {
    PlatformLEDMode.OFF: None,
    PlatformLEDMode.CONTINOUS: None,
    PlatformLEDMode.BLINK: None,
    PlatformLEDMode.ROTATE: None,
    PlatformLEDMode.PULSING: None,
    PlatformLEDMode.CHASE: None,
}


class VersionGates:
    """supports_<command>_command properties for commands that older firmware lacks.

    Mixed into Mainboard, which provides firmware_version.
    """

    @property
    def supports_update_firmware_command(self) -> bool:
        """Whether the mainboard knows UpdateFirmware (firmware v4.7.0 and later)"""
        version = self.firmware_version
        return version is not None \
            and (version.major, version.minor, version.patch) >= (4, 7, 0)

    @property
    def supports_set_led_color_command(self) -> bool:
        """Whether the mainboard knows SetLEDColor (firmware v4.7.0 and later)"""
        version = self.firmware_version
        return version is not None \
            and (version.major, version.minor, version.patch) >= (4, 7, 0)

    @property
    def supports_set_led_progress_command(self) -> bool:
        """Whether the mainboard knows SetLEDProgress (firmware v4.7.0 and later)"""
        version = self.firmware_version
        return version is not None \
            and (version.major, version.minor, version.patch) >= (4, 7, 0)

    @property
    def supports_is_idle_command(self) -> bool:
        """Whether the mainboard knows IsIdle (firmware v4.4.0 and later)"""
        version = self.firmware_version
        return version is not None \
            and (version.major, version.minor, version.patch) >= (4, 4, 0)

    @property
    def supports_get_firmware_commit_command(self) -> bool:
        """Whether the mainboard knows GetFirmwareCommit (firmware v4.7.0 and later)"""
        version = self.firmware_version
        return version is not None \
            and (version.major, version.minor, version.patch) >= (4, 7, 0)
