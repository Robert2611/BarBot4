"""A raw line link to the real mainboard, for the hardware replay (B-028).

Two transports, picked from the identifier:
- a Windows COM port (``COM4``): through ``serial_relay.ps1``, run with
  ``powershell.exe``. Works from WSL and from Windows. This is how a PC with
  the mainboard paired over Bluetooth reaches it.
- a Bluetooth MAC address (``30:AE:A4:9C:9E:7A``): a native RFCOMM socket, as
  the Pi app uses. Works on Linux with a Bluetooth adapter, e.g. on the Pi.

The link sends exact bytes and returns every received line, heartbeats
included, so the test sees the wire as it is. It does not use
``MainboardConnectionBluetooth`` on purpose: that class drops stale heartbeats.
"""
import logging
import queue
import re
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

RELAY_SCRIPT = Path(__file__).with_name("serial_relay.ps1")
# opening a Bluetooth COM port blocks until Windows gives up, about 60 s
RELAY_OPEN_TIMEOUT_SEC = 75
RFCOMM_CHANNEL = 1


class BoardLink:
    """Line based access to the mainboard. Subclasses provide the bytes."""

    def __init__(self):
        self._lines: "queue.Queue[Optional[str]]" = queue.Queue()
        self._reader: Optional[threading.Thread] = None
        self._closed = False

    def _start_reader(self):
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self):
        buffer = b""
        while True:
            try:
                chunk = self._receive()
            except Exception as error:  # pylint: disable=broad-except
                if not self._closed:
                    logger.warning("board link read failed: %s", error)
                chunk = b""
            if not chunk:
                self._lines.put(None)
                return
            buffer += chunk
            while b"\n" in buffer:
                raw, buffer = buffer.split(b"\n", 1)
                line = raw.decode("utf-8", errors="replace").replace("\r", "").strip()
                if line:
                    self._lines.put(line)

    def _receive(self) -> bytes:
        raise NotImplementedError

    def send_raw(self, data: bytes):
        """Send these exact bytes"""
        raise NotImplementedError

    def send_line(self, line: str):
        """Send a line with the "\\r\\n" ending the Pi uses"""
        self.send_raw(f"{line}\r\n".encode("utf-8"))

    def read_line(self, timeout: float) -> Optional[str]:
        """The next received line, None if nothing arrived within timeout seconds"""
        try:
            line = self._lines.get(timeout=timeout)
        except queue.Empty:
            return None
        if line is None:
            self._lines.put(None)
            raise ConnectionError("the board link was closed")
        return line

    def drain(self) -> list:
        """Remove and return every line received so far"""
        lines = []
        while True:
            try:
                line = self._lines.get_nowait()
            except queue.Empty:
                return lines
            if line is None:
                self._lines.put(None)
                raise ConnectionError("the board link was closed")
            lines.append(line)

    def close(self):
        """Close the link"""
        raise NotImplementedError


class WindowsSerialRelayLink(BoardLink):
    """A Windows COM port, through serial_relay.ps1"""

    def __init__(self, port: str):
        super().__init__()
        powershell = shutil.which("powershell.exe")
        if powershell is None:
            raise RuntimeError("powershell.exe not found, a COM port needs Windows or WSL")
        script = str(RELAY_SCRIPT)
        if shutil.which("wslpath"):
            script = subprocess.run(
                ["wslpath", "-w", script], capture_output=True, text=True, check=True).stdout.strip()
        self._windows_pid: Optional[int] = None
        self._process = subprocess.Popen(
            [powershell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", script, "-Port", port],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0)
        self._stderr: list = []
        opened = threading.Event()
        threading.Thread(target=self._read_stderr, args=(opened,), daemon=True).start()
        if not opened.wait(RELAY_OPEN_TIMEOUT_SEC) or self._process.poll() is not None:
            self.close()
            details = " ".join(self._stderr) or "no output"
            raise ConnectionError(f"could not open {port}: {details}")
        self._start_reader()

    def _read_stderr(self, opened: threading.Event):
        for raw in self._process.stderr:
            line = raw.decode("utf-8", errors="replace").strip()
            match = re.fullmatch(r"RELAY PID (\d+)", line)
            if match:
                self._windows_pid = int(match.group(1))
            elif line == "RELAY OPEN":
                opened.set()
            elif line:
                self._stderr.append(line)
        opened.set()

    def _receive(self) -> bytes:
        # a raw pipe (bufsize=0): read() returns what is available
        return self._process.stdout.read(1024)

    def send_raw(self, data: bytes):
        self._process.stdin.write(data)
        self._process.stdin.flush()

    def close(self):
        self._closed = True
        if self._process.poll() is None:
            try:
                self._process.stdin.close()
                self._process.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                self._process.kill()
        # Killing powershell.exe from WSL leaves the Windows process running,
        # and a hanging one keeps the COM port blocked.
        if self._windows_pid is not None:
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 f"Stop-Process -Id {self._windows_pid} -Force -ErrorAction SilentlyContinue"],
                capture_output=True, timeout=20, check=False)


class RfcommLink(BoardLink):
    """A native Bluetooth RFCOMM socket (Linux)"""

    def __init__(self, mac_address: str):
        super().__init__()
        self._socket = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
        self._socket.settimeout(10)
        self._socket.connect((mac_address, RFCOMM_CHANNEL))
        self._socket.settimeout(None)
        self._start_reader()

    def _receive(self) -> bytes:
        return self._socket.recv(1024)

    def send_raw(self, data: bytes):
        self._socket.sendall(data)

    def close(self):
        self._closed = True
        try:
            self._socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self._socket.close()


def open_board_link(identifier: str) -> BoardLink:
    """Open a link to the mainboard: a COM port name or a Bluetooth MAC address"""
    if re.fullmatch(r"COM\d+", identifier, re.IGNORECASE):
        return WindowsSerialRelayLink(identifier.upper())
    if re.fullmatch(r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", identifier):
        return RfcommLink(identifier)
    raise ValueError(f"{identifier!r} is neither a COM port nor a Bluetooth MAC address")


def wait_until(condition, timeout: float, interval: float = 0.05) -> bool:
    """Poll condition until it is true or timeout seconds passed"""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(interval)
    return condition()
