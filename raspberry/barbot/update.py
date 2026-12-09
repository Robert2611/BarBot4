"""Update the Pi software from GitHub without install.sh (B-046)

Every release and the "dev" prerelease ship a wheel (B-040). An update installs
that wheel with the pip of the running environment, which also installs new
Python dependencies from PyPI or piwheels, and runs barbot-setup, which copies
new standard recipes. The app then restarts itself. Everything else (apt
packages, the venv, an editable install) stays with install.sh.

    barbot-update            # install the latest release
    barbot-update --dev      # install the dev build
    barbot-update --check    # only show the versions

Going from a dev build back to the release is a downgrade, which pip does when
it is given the wheel.

A version that doesn't start must not lock the user out of the touchscreen
(step 4): the wheel is downloaded into `wheels/` in the data folder and kept,
together with the wheel of the version before (install.sh keeps the first one).
After installing, the old process starts the new version with `--check-start`
(offscreen, on the mockup mainboard). If that or barbot-setup fails, the kept
wheel of the version before is installed again and the app doesn't restart.
The System screen and `barbot-update --previous` go back to the kept version.

    barbot-update --previous # go back to the version installed before
"""
import argparse
import json
import logging
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from enum import Enum
from importlib import metadata
from typing import Callable, List, Optional

from barbot.logic.config.directories import data_directory

GITHUB_REPO = "Robert2611/BarBot4"
API_URL = "https://api.github.com/repos/{repo}/releases/{which}"
TIMEOUT_SEC = 15
# pip may download dependencies on a slow connection
INSTALL_TIMEOUT_SEC = 900
# the wheel holds the mainboard firmware too
DOWNLOAD_TIMEOUT_SEC = 120
# the start check runs the GUI for a few seconds (barbot.__main__.START_CHECK_SEC); a Pi is slow to import Qt
START_CHECK_TIMEOUT_SEC = 120


class Channel(Enum):
    """Where an update comes from: the value is the GitHub API path of the release"""
    RELEASE = "latest"
    DEV = "tags/dev"


CHANNEL_NAMES = {
    Channel.RELEASE: "Release",
    Channel.DEV: "Entwicklungsversion",
}


class UpdateError(Exception):
    """An update could not be found or installed; the message is shown to the user (German)"""


@dataclass(frozen=True)
class Release:
    """A wheel on GitHub that can be installed"""
    channel: Channel
    tag: str
    version: str
    wheel_url: str


@dataclass(frozen=True)
class KeptWheel:
    """A wheel in the wheels folder, to install again without the network"""
    version: str
    path: str


def is_dev_version(version: Optional[str]) -> bool:
    """Whether a version is a dev build (4.8.1.dev3) rather than a release (4.8.0)"""
    return version is not None and ".dev" in version


def parse_release(channel: Channel, data) -> Release:
    """The barbot wheel of a release, from the GitHub API's JSON"""
    if not isinstance(data, dict):
        raise UpdateError("Unerwartete Antwort von GitHub")
    for asset in data.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        name = asset.get("name")
        url = asset.get("browser_download_url")
        if not isinstance(name, str) or not isinstance(url, str):
            continue
        version = wheel_version(name)
        if version is not None:
            return Release(channel, str(data.get("tag_name") or ""), version, url)
    raise UpdateError(f"{CHANNEL_NAMES[channel]}: kein Paket gefunden")


def fetch_release(channel: Channel, urlopen: Callable = urllib.request.urlopen) -> Release:
    """Ask GitHub for the newest wheel of the channel"""
    url = API_URL.format(repo=GITHUB_REPO, which=channel.value)
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "barbot-update",
    })
    try:
        with urlopen(request, timeout=TIMEOUT_SEC) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        logging.warning("Update: %s answered %s", url, e.code)
        if e.code == 404:
            raise UpdateError(f"{CHANNEL_NAMES[channel]}: nicht vorhanden") from e
        raise UpdateError(f"GitHub antwortet mit Fehler {e.code}") from e
    except (OSError, ValueError) as e:
        # URLError and timeouts are OSErrors, broken JSON is a ValueError
        logging.warning("Update: could not read %s: %s", url, e)
        raise UpdateError("Keine Verbindung zu GitHub") from e
    return parse_release(channel, data)


def installed_version() -> Optional[str]:
    """The version of the installed barbot package"""
    try:
        return metadata.version("barbot")
    except metadata.PackageNotFoundError:
        return None


def is_editable_install() -> bool:
    """Whether barbot runs from a checkout (pip install -e): it is updated with git, not here"""
    try:
        text = metadata.distribution("barbot").read_text("direct_url.json")
    except metadata.PackageNotFoundError:
        return False
    if not text:
        return False
    try:
        info = json.loads(text)
    except ValueError:
        return False
    return isinstance(info, dict) and bool((info.get("dir_info") or {}).get("editable"))


def wheel_directory() -> str:
    """The folder of the kept wheels, created when missing"""
    path = os.path.join(data_directory, "wheels")
    os.makedirs(path, exist_ok=True)
    return path


def wheel_version(file_name: str) -> Optional[str]:
    """The version in a barbot wheel's file name (barbot-<version>-py3-none-any.whl), else None"""
    parts = os.path.basename(file_name).split("-")
    if file_name.endswith(".whl") and len(parts) >= 3 and parts[0] == "barbot":
        return parts[1]
    return None


def kept_wheels() -> List[KeptWheel]:
    """The wheels in the wheels folder, newest first"""
    folder = wheel_directory()
    wheels = []
    for name in os.listdir(folder):
        version = wheel_version(name)
        if version is not None:
            wheels.append(KeptWheel(version, os.path.join(folder, name)))
    return sorted(wheels, key=lambda wheel: os.path.getmtime(wheel.path), reverse=True)


def _kept_wheel_of(version: Optional[str]) -> Optional[KeptWheel]:
    return next((wheel for wheel in kept_wheels() if wheel.version == version), None)


def previous_wheel() -> Optional[KeptWheel]:
    """The kept wheel of another version than the installed one, to go back to"""
    installed = installed_version()
    return next((wheel for wheel in kept_wheels() if wheel.version != installed), None)


def download(release: Release, urlopen: Callable = urllib.request.urlopen) -> KeptWheel:
    """Download the release's wheel into the wheels folder"""
    name = release.wheel_url.rsplit("/", 1)[-1]
    if wheel_version(name) != release.version:
        raise UpdateError(f"Unerwarteter Paketname: {name}")
    target = os.path.join(wheel_directory(), name)
    partial = target + ".part"
    request = urllib.request.Request(release.wheel_url, headers={"User-Agent": "barbot-update"})
    logging.info("Update: downloading %s", release.wheel_url)
    try:
        with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SEC) as response, open(partial, "wb") as file:
            shutil.copyfileobj(response, file)
    except OSError as e:
        # HTTPError and URLError are OSErrors too
        logging.warning("Update: could not download %s: %s", release.wheel_url, e)
        if os.path.exists(partial):
            os.remove(partial)
        raise UpdateError("Download fehlgeschlagen") from e
    os.replace(partial, target)
    return KeptWheel(release.version, target)


def install_commands(wheel: KeptWheel) -> List[List[str]]:
    """The commands an update runs: install the wheel, then barbot-setup"""
    return [
        [sys.executable, "-m", "pip", "install", "--no-input", "--disable-pip-version-check", wheel.path],
        [sys.executable, "-m", "barbot.setup"],
    ]


def start_check_command() -> List[str]:
    """Start the installed version for a few seconds, offscreen on the mockup mainboard"""
    return [sys.executable, "-m", "barbot", "--check-start"]


def _run(command: List[str], run: Callable, timeout: int, env=None):
    """Run a command; raises UpdateError with the last line of its output when it fails"""
    try:
        result = run(command, capture_output=True, text=True, timeout=timeout, check=False, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        logging.error("Update: %s failed: %s", command, e)
        raise UpdateError("Installation fehlgeschlagen") from e
    logging.info("Update: %s\n%s%s", " ".join(command), result.stdout, result.stderr)
    if result.returncode != 0:
        raise UpdateError(f"Installation fehlgeschlagen: {_last_line(result.stderr or result.stdout)}")


def _set_up_and_check(wheel: KeptWheel, run: Callable):
    """barbot-setup and the start check of the installed wheel"""
    setup = install_commands(wheel)[1]
    _run(setup, run, INSTALL_TIMEOUT_SEC)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    try:
        _run(start_check_command(), run, START_CHECK_TIMEOUT_SEC, env)
    except UpdateError as e:
        raise UpdateError(f"{wheel.version} startet nicht") from e


def install_wheel(wheel: KeptWheel, run: Callable = subprocess.run):
    """Install a kept wheel and run barbot-setup and the start check. If any of them fails,
    the wheel is removed and the one of the version installed before is installed again,
    when one is kept."""
    before = installed_version()
    previous = _kept_wheel_of(before)
    if previous is not None and previous.path == wheel.path:
        previous = None  # the same version again: nothing else to go back to
    logging.info("Update: installing %s over %s (kept: %s)", wheel.path, before,
                 previous.path if previous else "none")
    try:
        # a failed pip may leave a half installed version: go back after it too
        _run(install_commands(wheel)[0], run, INSTALL_TIMEOUT_SEC)
        _set_up_and_check(wheel, run)
    except UpdateError as e:
        logging.error("Update: %s failed: %s", wheel.version, e)
        # never offer it again as the version to go back to
        os.remove(wheel.path)
        if previous is None:
            raise UpdateError(f"{e}. Keine vorherige Version gespeichert: bitte install.sh ausführen.") from e
        for command in install_commands(previous):
            _run(command, run, INSTALL_TIMEOUT_SEC)
        logging.info("Update: went back to %s", previous.version)
        raise UpdateError(f"{e}. {previous.version} wurde wiederhergestellt.") from e
    _remove_wheels_except(wheel, previous)
    logging.info("Update: version %s installed", wheel.version)


def _remove_wheels_except(*keep: Optional[KeptWheel]):
    """Keep only the installed wheel and the one of the version before"""
    paths = {os.path.normcase(wheel.path) for wheel in keep if wheel is not None}
    for wheel in kept_wheels():
        if os.path.normcase(wheel.path) not in paths:
            logging.info("Update: removing %s", wheel.path)
            os.remove(wheel.path)


def install(release: Release, run: Callable = subprocess.run, urlopen: Callable = urllib.request.urlopen):
    """Download the release's wheel and install it with install_wheel()"""
    logging.info("Update: installing %s %s from %s", release.channel.name, release.version, release.wheel_url)
    install_wheel(download(release, urlopen), run)


def install_previous(run: Callable = subprocess.run) -> KeptWheel:
    """Go back to the kept wheel of the version before"""
    wheel = previous_wheel()
    if wheel is None:
        raise UpdateError("Keine vorherige Version gespeichert")
    install_wheel(wheel, run)
    return wheel


def _last_line(text: Optional[str]) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else "unbekannter Fehler"


def main(argv: Optional[List[str]] = None, urlopen: Callable = urllib.request.urlopen,
         run: Callable = subprocess.run) -> int:
    """barbot-update: install the latest release or the dev build"""
    parser = argparse.ArgumentParser(description="Update BarBot from its GitHub releases")
    parser.add_argument("--dev", action="store_true", help="install the dev build instead of the latest release")
    parser.add_argument("--check", action="store_true", help="only show the installed and the available version")
    parser.add_argument("--previous", action="store_true",
                        help="go back to the version installed before (its wheel is kept)")
    args = parser.parse_args(argv)
    channel = Channel.DEV if args.dev else Channel.RELEASE

    print(f"Installed: {installed_version() or 'unknown'}")
    if is_editable_install():
        print("This is an editable install: update it with git.")
        return 1
    try:
        if args.previous:
            wheel = install_previous(run)
            print(f"Installed {wheel.version}. Restart BarBot to use it.")
            return 0
        release = fetch_release(channel, urlopen)
        print(f"Available ({channel.name.lower()}): {release.version} ({release.tag})")
        if not args.check:
            install(release, run, urlopen)
            print(f"Installed {release.version}. Restart BarBot to use it.")
    except UpdateError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
