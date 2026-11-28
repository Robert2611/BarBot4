import os
from pathlib import Path
from unittest.mock import patch

from barbot import setup

STANDARD_RECIPES = Path(setup.__file__).parent.parent / "recipe-collections" / "standard"


def run_setup(config_dir: Path):
    with patch("barbot.setup.user_config_dir", return_value=str(config_dir)):
        setup.main()


def test_setup_creates_folders_and_copies_recipes(tmp_path):
    run_setup(tmp_path)

    assert (tmp_path / "log").is_dir()
    shipped = sorted(p.name for p in STANDARD_RECIPES.glob("*.yaml"))
    copied = sorted(os.listdir(tmp_path / "recipes"))
    assert shipped, "no shipped recipes found"
    assert copied == shipped


def test_setup_keeps_existing_recipes(tmp_path):
    name = next(STANDARD_RECIPES.glob("*.yaml")).name
    recipes = tmp_path / "recipes"
    recipes.mkdir()
    (recipes / name).write_text("edited by user", encoding="utf-8")

    run_setup(tmp_path)

    assert (recipes / name).read_text(encoding="utf-8") == "edited by user"
