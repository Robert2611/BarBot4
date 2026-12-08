import logging
import socket
import subprocess
import time
from typing import Optional
from .base import MainboardConnection
from ..common import RawResponse, ResponseTypes

# module logger
logger = logging.getLogger(__name__)

CONNECTION_TIMEOUT = 1
# a line without line end longer than this is discarded as garbage
MAX_LINE_LENGTH = 4096

class MainboardConnectionBluetooth(MainboardConnection):
    """Implementation of the MaimboardConnection using native bluetooth sockets"""
    def __init__(self):
        self._conn : socket.socket = None
        self._is_connected = False
        # received bytes that were not returned as a line yet
        self._buffer = b''

    @staticmethod
    def _get_known_devices() -> list[str]:
        """Get a list of known (paired or seen) devices from bluetoothctl"""
        try:
            result = subprocess.run(['bluetoothctl', 'devices'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                return result.stdout.splitlines()
        except Exception as e:
            logger.debug("Failed to get known devices: %s", e)
        return []

    @staticmethod
    def _find_bar_bot_in_device_list(devices: list[str]) -> Optional[str]:
        """Search for a 'Bar Bot' in a list of bluetoothctl device strings"""
        for line in devices:
            if "Bar Bot" in line:
                parts = line.split(maxsplit=2)
                if len(parts) >= 2:
                    mac = parts[1]
                    name = parts[2] if len(parts) > 2 else "Unknown"
                    logger.debug("Bar Bot found: %s (%s)", name, mac)
                    return mac
        return None

    @staticmethod
    def find_bar_bot() -> str:
        """Find all bluetooth devices nearby that have 'Bar Bot' in their name.
        Uses bluetoothctl for discovery.
        :returns: The mac address of the first found device that matches the name.
        """
        logger.info("Starting live scan for Bar Bots...")
        try:
            # We use --timeout to let bluetoothctl handle the duration
            # We parse the output of the scan command itself to find "New" or "Device" entries
            result = subprocess.run(
                ['bluetoothctl', '--timeout', '10', 'scan', 'on'], 
                capture_output=True, 
                text=True
            )
            # Find all MAC addresses in the output that are associated with "Bar Bot"
            # Format in scan output is typically: [CHG] Device XX:XX:XX:XX:XX:XX Name: Bar Bot ...
            # or: [NEW] Device XX:XX:XX:XX:XX:XX Bar Bot
            discovered_lines = result.stdout.splitlines()
            mac = MainboardConnectionBluetooth._find_bar_bot_in_device_list(discovered_lines)
            
            if mac:
                logger.info("Bar Bot found during live scan: %s", mac)
                return mac
            
            # fallback: check the general devices list one last time (in case it was found but output was different)
            logger.debug("No Bar Bot found in scan output, checking full device list...")
            mac = MainboardConnectionBluetooth._find_bar_bot_in_device_list(
                MainboardConnectionBluetooth._get_known_devices()
            )
            if mac:
                logger.info("Bar Bot found in updated device list: %s", mac)
                return mac

        except Exception as e:
            logger.debug("Bluetooth scan failed: %s", e)
            
        logger.warning("No Bar Bot found in bluetooth devices after live scan")
        return None

    @staticmethod
    def pair_device(mac_address: str) -> bool:
        """Pair and trust a device using bluetoothctl"""
        logger.info("Attempting to pair and trust device: %s", mac_address)
        try:
            # Note: pairing might fail if already paired, but that's okay
            subprocess.run(['bluetoothctl', 'pair', mac_address], timeout=10, capture_output=True)
            subprocess.run(['bluetoothctl', 'trust', mac_address], timeout=5, capture_output=True)
            return True
        except Exception as e:
            logger.error("Failed to pair/trust device %s: %s", mac_address, e)
            return False

    def _read_line_unsave(self) -> str:
        """Return the next line from the receive buffer, receiving more data if needed.

        Every line is returned once and in order, also when several lines
        arrive in one chunk or one line is split across chunks. Only a STATUS
        heartbeat that is followed by another complete line is skipped: the
        newer line supersedes it, and this keeps heartbeats that piled up
        while nobody was reading from queueing up (the board sends one every
        300 ms). Empty lines are skipped.
        """
        while True:
            line = self._pop_line()
            if line is not None:
                return line
            received = self._conn.recv(1024)
            if not received:
                raise ConnectionError("Connection closed by peer")
            self._buffer += received
            if b'\n' not in self._buffer and len(self._buffer) > MAX_LINE_LENGTH:
                logger.warning("read_line: no line end in %i bytes, discarding them", len(self._buffer))
                self._buffer = b''
                return ''

    def _pop_line(self) -> Optional[str]:
        """Take the next line from the receive buffer, None if there is no complete line."""
        while b'\n' in self._buffer:
            raw, self._buffer = self._buffer.split(b'\n', 1)
            line = raw.decode('utf-8', errors='replace').replace('\r', '').strip()
            if line == '':
                continue
            if line.split()[0] == ResponseTypes.STATUS.name and self._has_complete_line():
                # a newer line is already there, this heartbeat is stale
                continue
            return line
        return None

    def _has_complete_line(self) -> bool:
        """Whether the receive buffer holds a complete line that is not empty."""
        complete_lines = self._buffer.split(b'\n')[:-1]
        return any(line.strip() for line in complete_lines)

    def read_line(self) -> str:
        """Read the next line received on the mainboard connection.
        This command is blocking!
        :returns: The next line received. None, if the mainboard is not connected."""
        if self._conn is None:
            self._is_connected = False
            return None
        try:
            line = self._read_line_unsave()
        except (socket.error, ConnectionError) as e:
            self._is_connected = False
            logger.error("Read failed with error: %s", e)
            return None

        return line

    def send(self, line : str):
        if self._conn:
            self._conn.sendall(f"{line}\r\n".encode())

    def send_data(self, data: bytes):
        """Send raw bytes without a line ending (UpdateFirmware's image)"""
        if self._conn:
            self._conn.sendall(data)

    def connect(self, identifier: str = ""):
        """Connect to a bluetooth device with the given mac address.
        :param identifier: The mac address of the device to connect to."""
        mac_address = identifier
        if self._conn is not None:
            self._conn.close()
        self._buffer = b''
        try:
            # Create a native Bluetooth RFCOMM socket
            self._conn = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            self._conn.settimeout(5) # Set a generous timeout for connection
            
            # Try to connect
            try:
                self._conn.connect((mac_address, 1))
            except (socket.error, ConnectionError) as e:
                # If connection fails, it might be because the device is not paired/trusted
                logger.info("Initial connection failed, attempting to pair: %s", e)
                if MainboardConnectionBluetooth.pair_device(mac_address):
                    # try connecting again after pairing
                    self._conn.connect((mac_address, 1))
                else:
                    raise e

            self._conn.settimeout(CONNECTION_TIMEOUT)
            
            # read one line to make sure the mainboard has started (best-effort)
            try:
                _ = self.read_line()
            except Exception as e:
                logger.debug("Ignored exception while priming connection: %s", e)
            
            self._is_connected = True
            logger.info("Connection successful to %s", mac_address)
        except (socket.error, ConnectionError) as e:
            logger.warning("Connection failed to %s: %s", mac_address, e)
            self._is_connected = False
            self._conn = None
            return False
        return True

    def disconnect(self):
        """Disconnect from the mainboard by closing the bluetooth connection"""
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
        self._is_connected = False
        self._buffer = b''

    @property
    def is_connected(self) -> bool:
        return self._is_connected
