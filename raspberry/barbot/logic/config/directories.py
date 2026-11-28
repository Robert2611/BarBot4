"""Directory management"""

__all__ = [
    "DATA_DIRECTORY_ENV",
    "data_directory",
    "fixed_recipes_directory",
    "recipes_directory",
    "old_recipes_directory",
    "orders_directory",
    "log_directory",
]

import os

# Environment variable that overrides the data directory, e.g. for tests.
# It is read once at import time, so it must be set before barbot is imported.
DATA_DIRECTORY_ENV = "BARBOT_DATA_DIR"

# Data directory
data_directory = os.environ.get(DATA_DIRECTORY_ENV) or os.path.expanduser('~/.config/barbot/')

def _create_if_not_exists(*path):
    """Make directory if it does not exist
    :param path: Path elements
    :returns: The directory"""
    folder = os.path.join("", *path)
    if not os.path.exists(folder):
        os.makedirs(folder)
    return folder


# Create necessary directories
fixed_recipes_directory = _create_if_not_exists(data_directory, "fixed_recipes")
recipes_directory = _create_if_not_exists(data_directory, "recipes")
old_recipes_directory = _create_if_not_exists(data_directory, "old_recipes")
orders_directory = _create_if_not_exists(data_directory, "orders")
log_directory = _create_if_not_exists(data_directory, "log")
