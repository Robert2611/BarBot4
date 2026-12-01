"""The recipe edit screen uses the same name rules as the files (B-019)."""
import os
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from barbot.gui.view.user import RecipeNewOrEdit
from barbot.logic.config import BarBotConfig, PortConfiguration, get_ingredient_by_identifier
from barbot.logic.recipes import recipe_collection
from barbot.logic.recipes.recipe import Recipe, RecipeItem
from barbot.logic.recipes.recipe_collection import RecipeCollection


@pytest.fixture(name="recipes_dir")
def fixture_recipes_dir(tmp_path, monkeypatch):
    for name in ("recipes", "fixed", "old"):
        (tmp_path / name).mkdir()
    monkeypatch.setattr(recipe_collection, "recipes_directory", str(tmp_path / "recipes"))
    monkeypatch.setattr(recipe_collection, "fixed_recipes_directory", str(tmp_path / "fixed"))
    monkeypatch.setattr(recipe_collection, "old_recipes_directory", str(tmp_path / "old"))
    return tmp_path


@pytest.fixture(name="collection")
def fixture_collection(recipes_dir):
    collection = RecipeCollection()
    for name in ("Mojito", "Hey"):
        recipe = Recipe()
        recipe.name = name
        recipe.created = datetime(2024, 1, 1)
        recipe.items = [RecipeItem(get_ingredient_by_identifier("gin"), 4)]
        assert collection.add(recipe)
    collection.load()
    return collection


def open_editor(qtbot, collection, recipe):
    barbot = MagicMock()
    barbot.config = BarBotConfig(load_on_init=False)
    barbot.ports = PortConfiguration(load_on_init=False)
    view = RecipeNewOrEdit(barbot, collection, recipe)
    qtbot.addWidget(view)
    messages = []
    view.show_message_trigger.connect(messages.append)
    return view, messages


def recipe_named(collection, name):
    return next(r for r in collection._recipes if r.name == name)


@pytest.mark.parametrize("name", ["Hey?", "  Hey ", "Hey!!"])
def test_name_that_shares_a_file_is_refused(qtbot, collection, recipes_dir, name):
    view, messages = open_editor(qtbot, collection, recipe_named(collection, "Mojito"))
    view._name_widget.setText(name)
    view._save()
    assert messages == ["Ein Cocktail mit diesem Namen existiert bereits"]
    assert sorted(os.listdir(recipes_dir / "recipes")) == ["Hey.yaml", "Mojito.yaml"]


@pytest.mark.parametrize("name", ["", "!!!"])
def test_name_without_usable_characters_is_refused(qtbot, collection, name):
    view, messages = open_editor(qtbot, collection, recipe_named(collection, "Mojito"))
    view._name_widget.setText(name)
    view._save()
    assert messages == ["Bitte einen Namen eingeben"]


def test_rename_saves_the_clean_name_and_moves_the_old_file(qtbot, collection, recipes_dir):
    view, messages = open_editor(qtbot, collection, recipe_named(collection, "Mojito"))
    view._name_widget.setText("Mojito Spezial!")
    view._save()
    assert messages == ["Rezept gespeichert"]
    assert sorted(os.listdir(recipes_dir / "recipes")) == ["Hey.yaml", "Mojito Spezial.yaml"]
    assert os.listdir(recipes_dir / "old") == ["Mojito_001.yaml"]


def test_failed_save_is_reported(qtbot, collection, recipes_dir, monkeypatch):
    view, messages = open_editor(qtbot, collection, recipe_named(collection, "Mojito"))
    view._name_widget.setText("Neu")
    monkeypatch.setattr(Recipe, "save", lambda self, folder=None: False)
    view._save()
    assert messages == ["Rezept konnte nicht gespeichert werden"]
    # the original is still there (B-034)
    assert sorted(os.listdir(recipes_dir / "recipes")) == ["Hey.yaml", "Mojito.yaml"]
    assert os.listdir(recipes_dir / "old") == []
    assert any(r.name == "Mojito" for r in collection._recipes)
