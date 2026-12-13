import logging
import math
import re
from typing import Callable, Optional, Tuple
from .common import (
    ErrorType, CommunicationResult, RawResponse, ResponseTypes, WIRE_RESPONSE_TYPES,
    FirmwareVersion, decode_firmware_commit, decode_firmware_version, is_mainboard_error, ABORT, Command
)
from .protocol_spec import (
    VersionGates, FIRMWARE_UPDATE_CHUNK_SIZE, LEDMode, PlatformLEDMode, LED_MODE_SINCE, PLATFORM_LED_MODE_SINCE,
)
from .connection import MainboardConnection

# what a development build of the firmware reports (the placeholder of
# firmware/shared/Version.h); v4.6.0 reports it as well
DEVELOPMENT_FIRMWARE_VERSION = FirmwareVersion(99, 99, 99)

MAX_RETRIES = 3
# lines in a row that don't belong to a running Do command before giving up
MAX_UNEXPECTED_LINES = 10

_INTEGER_TEXT = re.compile(r"-?[0-9]+")


def format_parameter(parameter) -> str | None:
    """Format a command parameter the way the firmware reads it, or return None.

    The firmware ends a line at "." or "\\r", splits parameters at spaces and
    reads them with atoi, so only whole numbers can be sent. Whole floats
    (200.0) are sent as integers; anything else is refused (B-027).
    """
    if isinstance(parameter, bool):
        return None
    if isinstance(parameter, int):
        return str(parameter)
    if isinstance(parameter, float):
        if math.isfinite(parameter) and parameter.is_integer():
            return str(int(parameter))
        return None
    if isinstance(parameter, str) and _INTEGER_TEXT.fullmatch(parameter):
        return parameter
    return None


class Mainboard(VersionGates):
    """Class representing the mainboard of the barbot, it is used to handle the communication.

    The supports_<command>_command properties come from VersionGates (the spec's `since`)."""
    def __init__(self, connection: MainboardConnection):
        self._connection = connection
        self._error = None
        self._buffer: str = ""
        self._last_message_was_status_idle = False
        self._firmware_version: FirmwareVersion = FirmwareVersion(0, 0, 0)
        self._firmware_version_answered = False
        self._firmware_commit: Optional[str] = None
        # a development build that knows GetFirmwareCommit is newer than v4.6.0
        self._firmware_commit_answered = False

    @property
    def is_connected(self):
        """Get wether the mainboard is connected and ready"""
        return self._connection.is_connected

    @property
    def firmware_version(self):
        """Get the firmware version, only valid after connecting!"""
        return self._firmware_version

    @property
    def firmware_commit(self) -> Optional[str]:
        """The first hex digits of the commit a development build (v99.99.99) was
        built from (B-042), None if unknown: a release, a build without a commit,
        or firmware that can't tell (v4.6.0 reports v99.99.99 too)"""
        return self._firmware_commit

    def _has_firmware(self, since: Optional[Tuple[int, int, int]]) -> bool:
        """Whether the board's firmware is `since` or newer. A development
        build (v99.99.99) counts only if it answered GetFirmwareCommit: v4.6.0
        reports v99.99.99 too."""
        if since is None:
            return True
        version = self._firmware_version
        if (version.major, version.minor, version.patch) < since:
            return False
        return version != DEVELOPMENT_FIRMWARE_VERSION or self._firmware_commit_answered

    def supports_led_mode(self, mode: LEDMode) -> bool:
        """Whether the board shows this strip mode (SetLED). Older firmware
        ACKs a mode it doesn't know and shows nothing sensible."""
        return self._has_firmware(LED_MODE_SINCE.get(mode))

    def supports_platform_led_mode(self, mode: PlatformLEDMode) -> bool:
        """Whether the board takes this platform mode (PlatformLED). The
        balance board's own firmware version is unknown, so only modes without
        `since` are safe."""
        return self._has_firmware(PLATFORM_LED_MODE_SINCE.get(mode))

    @property
    def firmware_version_answered(self) -> bool:
        """Whether the board answered the last GetFirmwareVersion: with its
        version, or with NAK (legacy firmware, v0.0.0). False while it ignores
        commands, which it does until homing has finished (B-043)."""
        return self._firmware_version_answered

    def read_non_status_message(self) -> RawResponse:
        """Read a response message.
        If a status message is read instead, discard it and continue listening"""
        message = self.read_message()
        # skip one heartbeat, it may have been sent just before the command
        # arrived. The board answers Set and Get at once, so a second one means
        # it ignores commands (startup, transcript commands_ignored_during_startup)
        if message.message_type == ResponseTypes.STATUS:
            logging.info("Status message discarded")
            message = self.read_message()
        return message

    def connect(self, identifier: str):
        """Connect to the mainboard"""
        self._connection.connect(identifier)
        if not self._connection.is_connected:
            return False
        if not self.read_firmware_version():
            if self._firmware_version_answered:
                logging.warning("Could not read firmware version, probably legacy")
            else:
                logging.info("Mainboard ignores commands, probably still homing")
        return self._connection.is_connected

    def read_firmware_version(self) -> bool:
        """Ask the board for its firmware version (GetFirmwareVersion) and keep
        it in firmware_version, v0.0.0 if there was no answer.

        :returns: whether the board answered
        """
        response = self.get(Command.GET_FIRMWARE_VERSION)
        self._firmware_version_answered = \
            response.was_successful or response.error == ErrorType.NACK_RECEIVED
        if response.was_successful and len(response.return_parameters) > 0:
            try:
                self._firmware_version = decode_firmware_version(int(response.return_parameters[0]))
            except ValueError:
                logging.warning("Invalid firmware version '%s'", response.return_parameters[0])
            else:
                logging.info("Firmware version is: %s", self._firmware_version)
                self._firmware_commit = self._read_firmware_commit()
                return True
        self._firmware_version = FirmwareVersion(0, 0, 0)
        self._firmware_commit = None
        self._firmware_commit_answered = False
        return False

    def _read_firmware_commit(self) -> Optional[str]:
        """Ask a development build which commit it was built from. A release
        is told apart by its version, so it isn't asked."""
        self._firmware_commit_answered = False
        if self._firmware_version != DEVELOPMENT_FIRMWARE_VERSION or not self.supports_get_firmware_commit_command:
            return None
        response = self.get(Command.GET_FIRMWARE_COMMIT)
        self._firmware_commit_answered = response.was_successful
        if not response.was_successful or not response.return_parameters:
            # v4.6.0 reports v99.99.99 too, but doesn't know the command
            logging.info("Firmware commit is unknown")
            return None
        try:
            commit = decode_firmware_commit(int(response.return_parameters[0]))
        except ValueError:
            logging.warning("Invalid firmware commit '%s'", response.return_parameters[0])
            return None
        logging.info("Firmware commit is: %s", commit or "unknown")
        return commit

    def disconnect(self):
        """Disconnect from the mainboard"""
        self._connection.disconnect()

    def find_bar_bot(self):
        """Find available mainboards, get the first one """
        return self._connection.find_bar_bot()

    def send_command_and_read_response(self, command, *parameters: int | str) -> CommunicationResult:
        """Send a command and read back its response from the mainboard.
        
        :param command: Command name
        :param parameters: Parameter for the controller command
        :returns: CommunicationResult
        """
        if not self.send_command(command, *parameters):
            return CommunicationResult(error=ErrorType.SEND_FAILED)
        # wait for the response
        message = self.read_non_status_message()
        message_type = message.message_type
        if message_type == ResponseTypes.COMM_ERROR:
            # nothing arrived, or the connection is lost
            return CommunicationResult(ErrorType.COMM_ERROR)
        if message_type == ResponseTypes.INVALID:
            return CommunicationResult(ErrorType.WRONG_ANSWER)
        # check if the result is for the command we sent
        if message.command != command:
            return CommunicationResult(ErrorType.ANSWER_FOR_WRONG_COMMAND)
        if message_type == ResponseTypes.ACK:
            # an ack can include more info
            return CommunicationResult(return_parameters=message.parameters)
        if message_type == ResponseTypes.NAK:
            return CommunicationResult(ErrorType.NACK_RECEIVED)
        if message_type == ResponseTypes.ERROR:
            return _error_result(message)
        return CommunicationResult(ErrorType.WRONG_ANSWER)

    def do(self, command, *parameters: int | str) -> CommunicationResult:
        """
        Send a DO command to the controller and wait for it to finish
        
        :param command: Command name
        :param parameters: Parameter for the controller command
        :returns: CommunicationResult
        """
        retries_left = MAX_RETRIES
        # make sure to always run the loop once
        while retries_left > 0:
            result = self.send_command_and_read_response(command, *parameters)
            if result.was_successful:
                # acknowledged: the board runs the command now. Never send it
                # again from here on, only wait for its end.
                return self._wait_until_done(command)
            if is_mainboard_error(result.error):
                break
            logging.warning("try_do with '%s', failed attempt: %s", command, result.error.name)
            retries_left -= 1

        # when no retries are left the last error is still in the result variable
        return result

    def _wait_until_done(self, command: str) -> CommunicationResult:
        """Wait for DONE or ERROR of an acknowledged Do command. Heartbeats of the
        command are expected; other lines (noise, stale answers, nothing read)
        are logged and skipped, up to MAX_UNEXPECTED_LINES in a row."""
        unexpected = 0
        while True:
            message = self.read_message()
            if message.message_type == ResponseTypes.COMM_ERROR and not self.is_connected:
                return CommunicationResult(ErrorType.COMM_ERROR)
            if message.command == command:
                if message.message_type == ResponseTypes.DONE:
                    return CommunicationResult()
                if message.message_type == ResponseTypes.ERROR:
                    return _error_result(message)
                if message.message_type == ResponseTypes.STATUS:
                    unexpected = 0
                    continue
            unexpected += 1
            logging.warning("Waiting for '%s' to finish, unexpected message: %s %s %s",
                            command, message.message_type.name, message.command,
                            " ".join(message.parameters))
            if unexpected >= MAX_UNEXPECTED_LINES:
                return CommunicationResult(ErrorType.WRONG_ANSWER)

    def update_firmware(self, image: bytes,
                        on_progress: Optional[Callable[[int, int], None]] = None) -> CommunicationResult:
        """Send a new firmware image with UpdateFirmware (B-038) and wait until
        the board has checked it. After success the board restarts into it, so
        the connection breaks.

        The command is sent once: had the board acknowledged it late, a repeated
        line would be read as part of the image. The image goes in chunks of
        FIRMWARE_UPDATE_CHUNK_SIZE, each only after the board acknowledged the
        previous one with the bytes received so far.

        :param image: the firmware image (mainboard_ota.bin)
        :param on_progress: called with (bytes sent, total) after every chunk
        :returns: CommunicationResult, FIRMWARE_UPDATE_FAILED/_TIMEOUT from the board
        """
        size = len(image)
        result = self.send_command_and_read_response(Command.UPDATE_FIRMWARE, size)
        if not result.was_successful:
            logging.warning("UpdateFirmware was not started: %s", result.error.name)
            return result
        for start in range(0, size, FIRMWARE_UPDATE_CHUNK_SIZE):
            chunk = image[start:start + FIRMWARE_UPDATE_CHUNK_SIZE]
            try:
                self._connection.send_data(chunk)
            except Exception:
                logging.exception("Sending the firmware image failed")
                return CommunicationResult(ErrorType.SEND_FAILED)
            sent = start + len(chunk)
            result = self._wait_for_update_progress(sent)
            if result is not None:
                return result
            if on_progress is not None:
                on_progress(sent, size)
        return self._wait_until_done(Command.UPDATE_FIRMWARE)

    def _wait_for_update_progress(self, expected: int) -> Optional[CommunicationResult]:
        """Wait until the board acknowledged `expected` bytes of the image: None
        then, else the result that ends the update (ERROR, lost connection,
        a wrong count or too many unexpected lines)"""
        unexpected = 0
        while True:
            message = self.read_message()
            if message.message_type == ResponseTypes.COMM_ERROR and not self.is_connected:
                return CommunicationResult(ErrorType.COMM_ERROR)
            if message.command == Command.UPDATE_FIRMWARE:
                if message.message_type == ResponseTypes.STATUS:
                    unexpected = 0
                    continue
                if message.message_type == ResponseTypes.ERROR:
                    return _error_result(message)
                if message.message_type == ResponseTypes.ACK and message.parameters:
                    if message.parameters[0] == str(expected):
                        return None
                    logging.error("UpdateFirmware: board has %s bytes, %i were sent",
                                  message.parameters[0], expected)
                    return CommunicationResult(ErrorType.WRONG_ANSWER)
            unexpected += 1
            logging.warning("UpdateFirmware: unexpected message %s %s %s", message.message_type.name,
                            message.command, " ".join(message.parameters))
            if unexpected >= MAX_UNEXPECTED_LINES:
                return CommunicationResult(ErrorType.WRONG_ANSWER)

    def set(self, command, *parameters: int | str) -> CommunicationResult:
        """
        Send a SET command to the controller
        
        :param command: Command name
        :param parameters: Parameter for the controller command
        :returns: Whether the command executed successfuly
        """
        retries_left = MAX_RETRIES
        # make sure to always run the loop once
        while retries_left > 0:
            result = self.send_command_and_read_response(command, *parameters)
            if result.was_successful:
                # at success, exit the loop
                break
            logging.warning("try_set with '%s', failed attempt: %s", command, result.error.name)
            retries_left -= 1

        # at success or when no retries are left
        # if it failed, the last error is still in the result variable
        return result

    def get(self, command, *parameters: int | str) -> CommunicationResult:
        """
        Send a GET command to the controller
        
        :param command: Command name
        :param parameters: Parameter for the controller command
        :returns: CommunicationResult containing the returned value on success
        """
        retries_left = MAX_RETRIES
        # make sure to always run the loop once
        while retries_left > 0:
            result = self.send_command_and_read_response(command, *parameters)
            if result.was_successful:
                # at success, first check if we actually received a value
                if len(result.return_parameters) == 0:
                    result.error = ErrorType.NO_RESULT_SENT
                else:
                    break
            logging.warning("try_get with '%s', failed attempt: %s", command, result.error.name)
            retries_left -= 1

        # at success or when no retries are left
        # if it failed, the last error is still in the result variable
        return result

    def send_abort(self):
        """Send a command to abort the currently running command"""
        self.send_command(ABORT)

    def send_command(self, command, *parameters: int | str) -> bool:
        """Send a command to the mainboard.
        This will not wait for any response.
        Parameters must be whole numbers, see format_parameter(); otherwise
        nothing is sent and False is returned."""
        formatted = [format_parameter(p) for p in parameters]
        if None in formatted:
            logging.error(
                "Refused to send '%s' with parameters %r: the firmware only reads whole numbers",
                command, parameters,
            )
            return False
        if self.is_connected:
            line = " ".join([command, *formatted])
            if command != Command.IS_IDLE:
                logging.debug("-> '%s'", line)
            try:
                self._connection.send(line)
                return True
            except Exception:
                logging.exception("Send command failed")
        return False

    def read_message(self) -> RawResponse:
        """Read a response message from the mainboard.
        :returns: Response object containing information about the response or errors """
        if not self.is_connected:
            return RawResponse(ResponseTypes.COMM_ERROR, "port not open")
        line = self._connection.read_line()
        if not line:
            return RawResponse(ResponseTypes.COMM_ERROR, "empty line read")
        tokens = line.split()
        if not tokens:
            return RawResponse(ResponseTypes.COMM_ERROR, "no tokens in line")

        # Do not repeat status messages over and over again
        is_idle_message = self._is_status_message(tokens) or self._is_is_idle_message(tokens)
        do_logging = not is_idle_message or not self._last_message_was_status_idle
        if do_logging:
            logging.debug("<- '%s'", line)
        self._last_message_was_status_idle = is_idle_message

        # expected format: <Type> <Command> [Parameter1] [Parameter2] ...
        if tokens[0] not in WIRE_RESPONSE_TYPES:
            return RawResponse(ResponseTypes.INVALID, "unknown type", tokens)
        if len(tokens) < 2:
            return RawResponse(ResponseTypes.INVALID, "wrong format", tokens)
        return RawResponse(ResponseTypes[tokens[0]], tokens[1], tokens[2:])

    def _is_status_message(self, tokens):
        return tokens == ["STATUS", "IDLE"]

    def _is_is_idle_message(self, tokens):
        return tokens == ["ACK", Command.IS_IDLE, "1"]


def _error_result(message: RawResponse) -> CommunicationResult:
    """The result of an ERROR line: `ERROR <command> <code> <parameter>`, where
    code is one of the mainboard's error numbers (ErrorType 33 and up)"""
    try:
        error = ErrorType(int(message.parameters[0]))
    except (ValueError, IndexError):
        return CommunicationResult(ErrorType.WRONG_ANSWER)
    if not is_mainboard_error(error):
        return CommunicationResult(ErrorType.WRONG_ANSWER)
    return CommunicationResult(error, message.parameters[1:])
