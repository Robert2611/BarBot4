"""Version of the installed barbot package

setuptools-scm computes it from git when the package is built (B-040): "4.8.0"
for the release v4.8.0, "4.8.1.dev3" for a build three commits after it.
An editable install keeps the version of the moment it was installed.
"""
from importlib import metadata
from typing import Optional


def _get_version() -> Optional[str]:
    """The installed version, or None when barbot runs without being installed"""
    try:
        return metadata.version("barbot")
    except metadata.PackageNotFoundError:
        return None


version = _get_version()
