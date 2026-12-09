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
"""
import argparse
import json
import logging
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from enum import Enum
from importlib import metadata
from typing import Callable, List, Optional

GITHUB_REPO = "Robert2611/BarBot4"
API_URL = "https://api.github.com/repos/{repo}/releases/{which}"
TIMEOUT_SEC = 15
# pip may download dependencies on a slow connection
INSTALL_TIMEOUT_SEC = 900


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
        # barbot-<version>-py3-none-any.whl
        parts = name.split("-")
        if name.endswith(".whl") and len(parts) >= 3 and parts[0] == "barbot":
            return Release(channel, str(data.get("tag_name") or ""), parts[1], url)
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


def install_commands(release: Release) -> List[List[str]]:
    """The commands an update runs: install the wheel, then barbot-setup"""
    return [
        [sys.executable, "-m", "pip", "install", "--no-input", "--disable-pip-version-check",
         release.wheel_url],
        [sys.executable, "-m", "barbot.setup"],
    ]


def install(release: Release, run: Callable = subprocess.run):
    """Install the release into the running environment and run barbot-setup"""
    logging.info("Update: installing %s %s from %s", release.channel.name, release.version, release.wheel_url)
    for command in install_commands(release):
        try:
            result = run(command, capture_output=True, text=True, timeout=INSTALL_TIMEOUT_SEC, check=False)
        except (OSError, subprocess.SubprocessError) as e:
            logging.error("Update: %s failed: %s", command, e)
            raise UpdateError("Installation fehlgeschlagen") from e
        logging.info("Update: %s\n%s%s", " ".join(command), result.stdout, result.stderr)
        if result.returncode != 0:
            raise UpdateError(f"Installation fehlgeschlagen: {_last_line(result.stderr or result.stdout)}")
    logging.info("Update: version %s installed", release.version)


def _last_line(text: Optional[str]) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else "unbekannter Fehler"


def main(argv: Optional[List[str]] = None, urlopen: Callable = urllib.request.urlopen,
         run: Callable = subprocess.run) -> int:
    """barbot-update: install the latest release or the dev build"""
    parser = argparse.ArgumentParser(description="Update BarBot from its GitHub releases")
    parser.add_argument("--dev", action="store_true", help="install the dev build instead of the latest release")
    parser.add_argument("--check", action="store_true", help="only show the installed and the available version")
    args = parser.parse_args(argv)
    channel = Channel.DEV if args.dev else Channel.RELEASE

    print(f"Installed: {installed_version() or 'unknown'}")
    if is_editable_install():
        print("This is an editable install: update it with git.")
        return 1
    try:
        release = fetch_release(channel, urlopen)
        print(f"Available ({channel.name.lower()}): {release.version} ({release.tag})")
        if not args.check:
            install(release, run)
            print(f"Installed {release.version}. Restart BarBot to use it.")
    except UpdateError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
