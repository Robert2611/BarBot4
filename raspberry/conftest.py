"""Test-wide setup that has to happen before any barbot module is imported.

This file lives outside the barbot package so pytest loads it first.
"""
import os
import shutil
import tempfile

# Keep tests away from the real ~/.config/barbot: barbot reads the data
# directory once at import time, so the override must be set right here.
_test_data_directory = tempfile.mkdtemp(prefix="barbot-test-data-")
os.environ["BARBOT_DATA_DIR"] = _test_data_directory


def pytest_sessionfinish(session, exitstatus):  # pylint: disable=unused-argument
    """Remove the temporary data directory after the test run"""
    shutil.rmtree(_test_data_directory, ignore_errors=True)
