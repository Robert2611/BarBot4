from enum import Enum, auto
from functools import total_ordering
from dataclasses import dataclass
from typing import List, NamedTuple, Optional

# The protocol values (error codes, board addresses, LED modes, command names
# and ranges) are generated from protocol/protocol.yaml
from .protocol_spec import (  # noqa: F401  (re-exported)
    ABORT, COMMANDS, Command, CommandSpec, Parameter,
    BoardType, ErrorType, LEDMode, PlatformLEDMode,
    FIRMWARE_VERSION_MAJOR_FACTOR, FIRMWARE_VERSION_MINOR_FACTOR, FIRMWARE_COMMIT_HEX_DIGITS,
)

def is_mainboard_error(error: ErrorType) -> bool:
    """Return True when an ErrorType represents a mainboard-reported error.

    Mainboard error codes are below COMM_ERROR (generated codes start at 101).
    Exclude ErrorType.NONE from being treated as a mainboard error.
    """
    return error is not None and error != ErrorType.NONE and error.value < ErrorType.COMM_ERROR.value

class ResponseTypes(Enum):
    """Types of messages that can be received from the mainboard"""
    ACK = auto()
    NAK = auto()
    DONE = auto()
    ERROR = auto()
    STATUS = auto()
    COMM_ERROR = auto()
    TIMEOUT = auto()
    # a line that isn't a valid message (Pi side only, the board never sends it)
    INVALID = auto()


# the message types the mainboard actually sends
WIRE_RESPONSE_TYPES = ("ACK", "NAK", "DONE", "ERROR", "STATUS")

@total_ordering
@dataclass
class FirmwareVersion:
    """Firmware version handling"""
    major: int
    minor: int
    patch: int

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, FirmwareVersion):
            return NotImplemented
        return self._to_int() == other._to_int()

    def __lt__(self, other: 'FirmwareVersion') -> bool:
        return self._to_int() < other._to_int()

    def _to_int(self) -> int:
        return (self.major * FIRMWARE_VERSION_MAJOR_FACTOR + self.minor * FIRMWARE_VERSION_MINOR_FACTOR
                + self.patch)

    def __str__(self) -> str:
        return f"v{self.major}.{self.minor}.{self.patch}"

def decode_firmware_version(version: int) -> FirmwareVersion:
    """Decode a firmware version string comming from the mainboard"""
    version = int(version)
    major, version = divmod(version, FIRMWARE_VERSION_MAJOR_FACTOR)
    minor, patch = divmod(version, FIRMWARE_VERSION_MINOR_FACTOR)
    return FirmwareVersion(major=major, minor=minor, patch=patch)

def decode_firmware_commit(value: int) -> Optional[str]:
    """The commit a GetFirmwareCommit answer stands for, as its first hex digits
    ('1a2b3c4'), or None for 0: a build without a commit (B-042)"""
    value = int(value)
    if value <= 0:
        return None
    return f"{value:0{FIRMWARE_COMMIT_HEX_DIGITS}x}"

class CommunicationResult():
    """Result of a command sent to the mainboard"""
    def __init__(self, error: ErrorType = ErrorType.NONE, return_parameters: List[str] = None):
        self.error: ErrorType = error
        self.return_parameters: List[str] = [] if return_parameters is None else return_parameters

    @property
    def was_successful(self):
        """Get whether an error code was set"""
        return self.error == ErrorType.NONE

class RawResponse(NamedTuple):
    """A raw message received from the mainboard"""
    message_type: ResponseTypes
    command: str
    parameters: List[str] = []
