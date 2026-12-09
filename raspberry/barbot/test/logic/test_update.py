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


def test_install_runs_pip_then_setup_with_the_running_python():
    run = Runner()
    update.install(RELEASE, run)
    pip, setup = run.commands
    assert pip[:4] == [sys.executable, "-m", "pip", "install"]
    assert pip[-1] == WHEEL_URL
    assert setup == [sys.executable, "-m", "barbot.setup"]


def test_a_failing_pip_stops_before_setup():
    run = Runner(1)
    with pytest.raises(UpdateError, match="Installation fehlgeschlagen: ERROR: no space left"):
        update.install(RELEASE, run)
    assert len(run.commands) == 1


def test_a_failing_setup_fails_the_update():
    run = Runner(0, 2)
    with pytest.raises(UpdateError):
        update.install(RELEASE, run)
    assert len(run.commands) == 2


@pytest.mark.parametrize("error", [OSError("no python"), subprocess.TimeoutExpired("pip", 900)])
def test_pip_that_cannot_run(error):
    with pytest.raises(UpdateError, match="Installation fehlgeschlagen"):
        update.install(RELEASE, Runner(error=error))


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
def fixture_wheel_install(monkeypatch):
    monkeypatch.setattr(update, "is_editable_install", lambda: False)
    monkeypatch.setattr(update, "installed_version", lambda: "4.7.0")


def test_cli_installs_the_release(wheel_install, capsys):  # pylint: disable=unused-argument
    run = Runner()
    assert update.main([], answering(release_json()), run) == 0
    assert run.commands[0][-1] == WHEEL_URL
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


def test_cli_refuses_an_editable_install(monkeypatch):
    monkeypatch.setattr(update, "is_editable_install", lambda: True)
    run = Runner()
    assert update.main([], answering(release_json()), run) == 1
    assert run.commands == []
