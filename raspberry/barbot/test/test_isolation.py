import os

from barbot.logic.config import directories
from barbot.logic.config.barbot_config import BarBotConfig
from barbot.logic.config.port_config import PortConfiguration


def test_data_directory_is_the_test_override():
    assert directories.data_directory == os.environ[directories.DATA_DIRECTORY_ENV]
    real_directory = os.path.realpath(os.path.expanduser("~/.config/barbot"))
    assert os.path.realpath(directories.data_directory) != real_directory


def test_all_data_folders_are_inside_the_test_directory():
    root = os.path.realpath(directories.data_directory)
    for folder in (
        directories.fixed_recipes_directory,
        directories.recipes_directory,
        directories.old_recipes_directory,
        directories.orders_directory,
        directories.log_directory,
    ):
        assert os.path.realpath(folder).startswith(root + os.sep)


def test_config_files_are_written_to_the_test_directory():
    config = BarBotConfig()
    ports = PortConfiguration()
    config.save()
    ports.save()
    assert os.path.isfile(os.path.join(directories.data_directory, "config.yaml"))
    assert os.path.isfile(os.path.join(directories.data_directory, "ports.yaml"))
