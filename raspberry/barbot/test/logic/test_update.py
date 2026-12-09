"""Software update from GitHub (B-046): finding the wheel of a release, installing it, the CLI.
Nothing here reaches the network or runs pip: urlopen and subprocess.run are replaced."""
# pylint: disable=missing-function-docstring
import io
import json
import subprocess
import sys
import urllib.error
from importlib import metadata

import pytest

from barbot import update
from barbot.update import Channel, Release, UpdateError

WHEEL_URL = "https://github.com/Robert2611/BarBot4/releases/download/v4.8.0/barbot-4.8.0-py3-none-any.whl"


def release_json(tag="v4.8.0", assets=None):
    if assets is None:
        assets = [
            {"name": "firmware.zip", "browser_download_url": "https://example.invalid/firmware.zip"},
            {"name": "barbot-4.8.0-py3-none-any.whl", "browser_download_url": WHEEL_URL},
        ]
    return {"tag_name": tag, "assets": assets}


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def answering(payload=None, error=None):
    """A urlopen that answers with payload (JSON or raw bytes) or raises error; it records the requests"""
    def urlopen(request, timeout):
        urlopen.requests.append((request, timeout))
        if error is not None:
            raise error
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return FakeResponse(body)
    urlopen.requests = []
    return urlopen


class Runner:
    """Stands in for subprocess.run: records the commands and answers with the given return codes"""

    def __init__(self, *returncodes, error=None):
        self.returncodes = list(returncodes)
        self.error = error
        self.commands = []

    def __call__(self, command, **kwargs):
        self.commands.append(command)
        assert kwargs["capture_output"] and kwargs["text"] and kwargs["timeout"] > 0
        if self.error is not None:
            raise self.error
        code = self.returncodes.pop(0) if self.returncodes else 0
        return subprocess.CompletedProcess(command, code, stdout="out\n", stderr="\nERROR: no space left\n\n" if code else "")


# --- finding the release ---------------------------------------------------------

def test_the_wheel_is_found_among_the_assets():
    release = update.parse_release(Channel.RELEASE, release_json())
    assert release == Release(Channel.RELEASE, "v4.8.0", "4.8.0", WHEEL_URL)


def test_a_dev_build_takes_its_version_from_the_wheel():
    data = release_json("dev", [{"name": "barbot-4.8.1.dev3-py3-none-any.whl", "browser_download_url": "u"}])
    release = update.parse_release(Channel.DEV, data)
    assert release.version == "4.8.1.dev3"
    assert release.tag == "dev"
    assert update.is_dev_version(release.version)
    assert not update.is_dev_version("4.8.0")
    assert not update.is_dev_version(None)


@pytest.mark.parametrize("data", [
    [],                                                       # not an object
    {"tag_name": "v4.5.0", "assets": []},                     # a release before the wheel
    {"tag_name": "v4.5.0"},
    {"assets": ["x", {"name": 3}, {"name": "barbot.whl", "browser_download_url": "u"},
                {"name": "other-1.0-py3-none-any.whl", "browser_download_url": "u"}]},
])
def test_no_wheel(data):
    with pytest.raises(UpdateError):
        update.parse_release(Channel.RELEASE, data)


def test_fetch_asks_the_api_of_the_channel():
    urlopen = answering(release_json())
    assert update.fetch_release(Channel.RELEASE, urlopen).wheel_url == WHEEL_URL
    urlopen_dev = answering(release_json("dev"))
    update.fetch_release(Channel.DEV, urlopen_dev)
    (request, timeout), = urlopen.requests
    assert request.full_url == "https://api.github.com/repos/Robert2611/BarBot4/releases/latest"
    assert request.get_header("User-agent") == "barbot-update"
    assert timeout == update.TIMEOUT_SEC
    assert urlopen_dev.requests[0][0].full_url.endswith("/releases/tags/dev")


@pytest.mark.parametrize("urlopen, message", [
    (answering(error=urllib.error.HTTPError("u", 404, "Not Found", {}, None)), "Entwicklungsversion: nicht vorhanden"),
    (answering(error=urllib.error.HTTPError("u", 403, "rate limit", {}, None)), "GitHub antwortet mit Fehler 403"),
    (answering(error=urllib.error.URLError("no route")), "Keine Verbindung zu GitHub"),
    (answering(error=TimeoutError()), "Keine Verbindung zu GitHub"),
    (answering(b"<html>"), "Keine Verbindung zu GitHub"),
])
def test_fetch_errors(urlopen, message):
    with pytest.raises(UpdateError, match=message):
        update.fetch_release(Channel.DEV, urlopen)


# --- installing ------------------------------------------------------------------

RELEASE = Release(Channel.RELEASE, "v4.8.0", "4.8.0", WHEEL_URL)
WHEEL_BYTES = b"PK the wheel"


class FakePip(Runner):
    """Stands in for subprocess.run in an environment: pip installs a wheel file (its version
    becomes the installed one), barbot-setup and the start check pass unless told otherwise"""

    def __init__(self, folder, installed="4.7.0"):
        super().__init__()
        self.folder = folder
        self.installed = installed
        self.broken = set()        # versions whose start check fails
        self.setup_fails = set()   # versions whose barbot-setup fails
        self.pip_fails = set()     # versions pip can't install
        self.envs = []

    def keep(self, version):
        """A wheel already in the wheels folder (install.sh or an earlier update put it there)"""
        path = self.folder / f"barbot-{version}-py3-none-any.whl"
        path.write_bytes(b"old")
        return str(path)

    def kept(self):
        return sorted(p.name for p in self.folder.iterdir())

    def __call__(self, command, **kwargs):
        self.envs.append(kwargs.get("env"))
        result = super().__call__(command, **kwargs)
        code = 0
        if command[2:4] == ["pip", "install"]:
            if update.wheel_version(command[-1]) in self.pip_fails:
                code = 1
            else:
                self.installed = update.wheel_version(command[-1])
        elif command[2] == "barbot.setup":
            code = 1 if self.installed in self.setup_fails else 0
        elif command[2:] == ["barbot", "--check-start"]:
            assert kwargs["timeout"] == update.START_CHECK_TIMEOUT_SEC
            code = 1 if self.installed in self.broken else 0
        return subprocess.CompletedProcess(command, code, stdout=result.stdout, stderr="Traceback\nImportError: x\n" if code else "")

    def steps(self):
        """What ran, in short: pip <version>, setup, check"""
        names = []
        for command in self.commands:
            if command[2] == "pip":
                names.append(f"pip {update.wheel_version(command[-1])}")
            else:
                names.append("setup" if command[2] == "barbot.setup" else "check")
        return names


@pytest.fixture(name="pip")
def fixture_pip(monkeypatch, tmp_path):
    folder = tmp_path / "wheels"
    folder.mkdir()
    fake = FakePip(folder)
    monkeypatch.setattr(update, "wheel_directory", lambda: str(folder))
    monkeypatch.setattr(update, "installed_version", lambda: fake.installed)
    return fake


def test_the_wheels_folder_is_in_the_data_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(update, "data_directory", str(tmp_path))
    assert update.wheel_directory() == str(tmp_path / "wheels")
    assert (tmp_path / "wheels").is_dir()


def test_install_downloads_the_wheel_then_runs_pip_setup_and_the_start_check(pip):
    urlopen = answering(WHEEL_BYTES)
    update.install(RELEASE, pip, urlopen)
    (request, timeout), = urlopen.requests
    assert request.full_url == WHEEL_URL
    assert timeout == update.DOWNLOAD_TIMEOUT_SEC
    path = str(pip.folder / "barbot-4.8.0-py3-none-any.whl")
    assert (pip.folder / "barbot-4.8.0-py3-none-any.whl").read_bytes() == WHEEL_BYTES
    install, setup, check = pip.commands
    assert install[:4] == [sys.executable, "-m", "pip", "install"]
    assert install[-1] == path
    assert setup == [sys.executable, "-m", "barbot.setup"]
    assert check == [sys.executable, "-m", "barbot", "--check-start"]
    assert pip.envs[2]["QT_QPA_PLATFORM"] == "offscreen"
    assert pip.installed == "4.8.0"


def test_the_wheel_before_is_kept_and_older_ones_removed(pip):
    pip.keep("4.6.0")
    pip.keep("4.7.0")
    (pip.folder / "notes.txt").write_text("not a wheel")
    update.install(RELEASE, pip, answering(WHEEL_BYTES))
    assert pip.kept() == ["barbot-4.7.0-py3-none-any.whl", "barbot-4.8.0-py3-none-any.whl", "notes.txt"]
    assert update.previous_wheel().version == "4.7.0"


@pytest.mark.parametrize("failure", ["broken", "setup_fails"])
def test_a_version_that_does_not_start_is_replaced_by_the_one_before(pip, failure):
    pip.keep("4.7.0")
    getattr(pip, failure).add("4.8.0")
    message = "4.8.0 startet nicht. 4.7.0 wurde wiederhergestellt." if failure == "broken" else \
        "Installation fehlgeschlagen: ImportError: x. 4.7.0 wurde wiederhergestellt."
    with pytest.raises(UpdateError, match=message):
        update.install(RELEASE, pip, answering(WHEEL_BYTES))
    expected = ["pip 4.8.0", "setup", "check"] if failure == "broken" else ["pip 4.8.0", "setup"]
    assert pip.steps() == expected + ["pip 4.7.0", "setup"]
    assert pip.installed == "4.7.0"
    # the broken one is not offered to go back to
    assert pip.kept() == ["barbot-4.7.0-py3-none-any.whl"]
    assert update.previous_wheel() is None


def test_without_a_kept_wheel_there_is_nothing_to_go_back_to(pip):
    pip.broken.add("4.8.0")
    with pytest.raises(UpdateError, match="4.8.0 startet nicht. Keine vorherige Version gespeichert: bitte install.sh"):
        update.install(RELEASE, pip, answering(WHEEL_BYTES))
    assert pip.steps() == ["pip 4.8.0", "setup", "check"]
    assert pip.kept() == []


def test_the_same_version_again_has_nothing_to_go_back_to(pip):
    pip.installed = "4.8.0"
    pip.keep("4.8.0")
    pip.broken.add("4.8.0")
    with pytest.raises(UpdateError, match="Keine vorherige Version gespeichert"):
        update.install(RELEASE, pip, answering(WHEEL_BYTES))


def test_a_failing_pip_goes_back_and_removes_the_wheel(pip):
    """pip may leave a half installed version; the wheel it couldn't install is never offered"""
    pip.keep("4.7.0")
    pip.pip_fails.add("4.8.0")
    with pytest.raises(UpdateError, match="Installation fehlgeschlagen: ImportError: x. 4.7.0 wurde wiederhergestellt."):
        update.install(RELEASE, pip, answering(WHEEL_BYTES))
    assert pip.steps() == ["pip 4.8.0", "pip 4.7.0", "setup"]
    assert pip.installed == "4.7.0"
    assert pip.kept() == ["barbot-4.7.0-py3-none-any.whl"]
    assert update.previous_wheel() is None


@pytest.mark.parametrize("error", [OSError("no python"), subprocess.TimeoutExpired("pip", 900)])
def test_pip_that_cannot_run(pip, error):
    pip.error = error
    with pytest.raises(UpdateError, match="Installation fehlgeschlagen"):
        update.install(RELEASE, pip, answering(WHEEL_BYTES))
    assert pip.kept() == []


class BrokenResponse(FakeResponse):
    def read(self, *args):
        raise ConnectionResetError("cut off")


@pytest.mark.parametrize("urlopen", [
    answering(error=urllib.error.HTTPError("u", 404, "Not Found", {}, None)),
    answering(error=urllib.error.URLError("no route")),
    lambda request, timeout: BrokenResponse(b""),
])
def test_a_failed_download_installs_nothing(pip, urlopen):
    with pytest.raises(UpdateError, match="Download fehlgeschlagen"):
        update.install(RELEASE, pip, urlopen)
    assert pip.commands == []
    assert pip.kept() == []


def test_a_wheel_whose_name_does_not_match_the_version(pip):
    release = Release(Channel.RELEASE, "v4.8.0", "4.8.0", "https://example.invalid/barbot-4.9.0-py3-none-any.whl")
    with pytest.raises(UpdateError, match="Unerwarteter Paketname"):
        update.install(release, pip, answering(WHEEL_BYTES))


def test_go_back_to_the_version_before(pip):
    pip.keep("4.6.0")
    pip.keep("4.7.0")
    assert update.previous_wheel().version == "4.6.0"
    assert update.install_previous(pip).version == "4.6.0"
    assert pip.steps() == ["pip 4.6.0", "setup", "check"]
    # and forward again
    assert update.previous_wheel().version == "4.7.0"
    assert pip.kept() == ["barbot-4.6.0-py3-none-any.whl", "barbot-4.7.0-py3-none-any.whl"]


def test_nothing_to_go_back_to(pip):
    pip.keep("4.7.0")
    with pytest.raises(UpdateError, match="Keine vorherige Version gespeichert"):
        update.install_previous(pip)
    assert pip.commands == []


def test_last_line_of_empty_output():
    assert update._last_line("") == "unbekannter Fehler"  # pylint: disable=protected-access


# --- what is installed -----------------------------------------------------------

class FakeDistribution:
    def __init__(self, direct_url):
        self.direct_url = direct_url

    def read_text(self, name):
        assert name == "direct_url.json"
        return self.direct_url


@pytest.mark.parametrize("direct_url, editable", [
    ('{"url": "file:///src", "dir_info": {"editable": true}}', True),
    ('{"url": "https://github.com/x.whl", "archive_info": {}}', False),  # a wheel from a URL
    (None, False),                                                       # from an index
    ("not json", False),
    ("[]", False),
])
def test_editable_install(monkeypatch, direct_url, editable):
    monkeypatch.setattr(metadata, "distribution", lambda name: FakeDistribution(direct_url))
    assert update.is_editable_install() == editable


def not_installed(name):
    raise metadata.PackageNotFoundError(name)


def test_not_installed(monkeypatch):
    monkeypatch.setattr(metadata, "distribution", not_installed)
    monkeypatch.setattr(metadata, "version", not_installed)
    assert not update.is_editable_install()
    assert update.installed_version() is None


def test_installed_version(monkeypatch):
    monkeypatch.setattr(metadata, "version", lambda name: "4.8.0")
    assert update.installed_version() == "4.8.0"


# --- barbot-update ---------------------------------------------------------------

@pytest.fixture(name="wheel_install")
def fixture_wheel_install(monkeypatch, pip):
    monkeypatch.setattr(update, "is_editable_install", lambda: False)
    return pip


class GitHub:
    """Answers the API with the release and the download with the wheel"""

    def __init__(self, data):
        self.data = data

    def __call__(self, request, timeout):
        if request.full_url.startswith("https://api.github.com/"):
            return FakeResponse(json.dumps(self.data).encode())
        return FakeResponse(WHEEL_BYTES)


def test_cli_installs_the_release(wheel_install, capsys):
    assert update.main([], GitHub(release_json()), wheel_install) == 0
    assert wheel_install.steps() == ["pip 4.8.0", "setup", "check"]
    out = capsys.readouterr().out
    assert "Installed: 4.7.0" in out
    assert "Available (release): 4.8.0 (v4.8.0)" in out


def test_cli_dev_check_installs_nothing(wheel_install, capsys):  # pylint: disable=unused-argument
    run = Runner()
    urlopen = answering(release_json("dev"))
    assert update.main(["--dev", "--check"], urlopen, run) == 0
    assert run.commands == []
    assert urlopen.requests[0][0].full_url.endswith("/tags/dev")
    assert "Available (dev)" in capsys.readouterr().out


def test_cli_reports_errors(wheel_install, capsys):  # pylint: disable=unused-argument
    assert update.main([], answering(error=urllib.error.URLError("x")), Runner()) == 1
    assert "Keine Verbindung zu GitHub" in capsys.readouterr().err


def test_cli_goes_back(wheel_install, capsys):
    wheel_install.keep("4.6.0")
    assert update.main(["--previous"], answering(error=AssertionError("no network")), wheel_install) == 0
    assert wheel_install.installed == "4.6.0"
    assert "Installed 4.6.0." in capsys.readouterr().out
    assert update.main(["--previous"], answering(), wheel_install) == 1
    assert "Keine vorherige Version gespeichert" in capsys.readouterr().err


def test_cli_refuses_an_editable_install(monkeypatch):
    monkeypatch.setattr(update, "is_editable_install", lambda: True)
    run = Runner()
    assert update.main([], answering(release_json()), run) == 1
    assert run.commands == []
