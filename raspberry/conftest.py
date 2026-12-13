"""Test-wide setup that has to happen before any barbot module is imported.

This file lives outside the barbot package so pytest loads it first.
"""
import importlib
import os
import shutil
import sys
import tempfile

_PREFIX = "barbot-test-data-"


def _inherited_test_data_directory():
    """The test data folder of the process this one was forked from, if any: mutmut (B-023)
    imports this file again in each forked child, whose barbot modules still hold the
    parent's folder"""
    inherited = os.environ.get("BARBOT_DATA_DIR", "")
    if os.path.basename(inherited).startswith(_PREFIX) and \
            os.path.dirname(inherited) == tempfile.gettempdir():
        return inherited
    return None


# Keep tests away from the real ~/.config/barbot: barbot reads the data
# directory once at import time, so the override must be set right here.
_test_data_directory = _inherited_test_data_directory()
_owns_test_data_directory = _test_data_directory is None
if _owns_test_data_directory:
    _test_data_directory = tempfile.mkdtemp(prefix=_PREFIX)
    os.environ["BARBOT_DATA_DIR"] = _test_data_directory

# ... and away from the display's real backlight (B-054): tests that need one make their own
os.environ["BARBOT_BACKLIGHT_DIR"] = os.path.join(_test_data_directory, "no-backlight")


def pytest_sessionstart(session):  # pylint: disable=unused-argument
    """Create the data folders again: barbot creates them once, when it is imported, and
    mutmut runs several test sessions in one process, each removing them at its end"""
    os.makedirs(_test_data_directory, exist_ok=True)
    directories = sys.modules.get("barbot.logic.config.directories")
    if directories is not None:
        importlib.reload(directories)


def pytest_sessionfinish(session, exitstatus):  # pylint: disable=unused-argument
    """Remove the temporary data directory after the test run, unless it is a parent's"""
    if _owns_test_data_directory:
        shutil.rmtree(_test_data_directory, ignore_errors=True)


# Hypothesis (B-019) picks the same examples on every run: the CI coverage gate
# (B-022) compares two runs, so coverage must not depend on random examples.
try:
    from hypothesis import settings as _hypothesis_settings
except ImportError:  # pragma: no cover - hypothesis is a dev dependency
    pass
else:
    _hypothesis_settings.register_profile("barbot", derandomize=True, deadline=None, database=None)
    _hypothesis_settings.load_profile("barbot")
