"""The app version comes from the installed package (B-040)"""
import importlib
import sys
from importlib import metadata

import barbot.logic

version_module = sys.modules["barbot.logic.version"]


def test_version_is_the_installed_package_version():
    assert barbot.logic.version == metadata.version("barbot")


def test_version_is_none_when_not_installed(monkeypatch):
    def not_installed(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", not_installed)
    assert version_module._get_version() is None


def test_the_version_is_no_longer_pinned_in_pyproject():
    """setuptools-scm computes it; a static version would win and be stale"""
    import tomllib  # pylint: disable=import-outside-toplevel
    from pathlib import Path  # pylint: disable=import-outside-toplevel

    pyproject = Path(importlib.import_module("barbot").__file__).parent.parent / "pyproject.toml"
    with open(pyproject, "rb") as f:
        project = tomllib.load(f)["project"]
    assert "version" not in project
    assert "version" in project["dynamic"]
