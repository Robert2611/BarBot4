"""Recipe names and their files: saving, renaming, deleting (B-019)."""
import os
from datetime import datetime

import pytest
from hypothesis import given, strategies as st

from barbot.logic.config import BarBotConfig, PortConfiguration, get_ingredient_by_identifier
from barbot.logic.config.ingredients import get_all_ingredients
from barbot.logic.recipes import recipe_collection
from barbot.logic.recipes.recipe import (
    Recipe, RecipeFilter, RecipeItem, clean_recipe_name, load_recipe_from_file, recipe_file_name,
)
from barbot.logic.recipes.recipe_collection import RecipeCollection


@pytest.fixture(name="dirs")
def fixture_dirs(tmp_path, monkeypatch):
    """Empty recipe folders for one test"""
    folders = {name: tmp_path / name for name in ("recipes", "fixed", "old")}
    for folder in folders.values():
        folder.mkdir()
    monkeypatch.setattr(recipe_collection, "recipes_directory", str(folders["recipes"]))
    monkeypatch.setattr(recipe_collection, "fixed_recipes_directory", str(folders["fixed"]))
    monkeypatch.setattr(recipe_collection, "old_recipes_directory", str(folders["old"]))
    return folders


def make_recipe(name: str, amount: int = 4) -> Recipe:
    recipe = Recipe()
    recipe.name = name
    recipe.created = datetime(2024, 5, 17, 10, 59, 49)
    recipe.items = [RecipeItem(get_ingredient_by_identifier("gin"), amount)]
    return recipe


def files(folder) -> list:
    return sorted(os.listdir(folder))


def reload_names(collection: RecipeCollection) -> list:
    collection.load()
    return sorted(r.name for r in collection._recipes)


@pytest.mark.parametrize("name, cleaned", [
    ("Mojito", "Mojito"),
    ("Grüne Fee", "Grüne Fee"),
    ("Piña Colada", "Piña Colada"),
    ("Hey!", "Hey"),
    ("AC/DC", "ACDC"),
    ("../../etc/passwd", "....etcpasswd"),
    ("  Space  ", "Space"),
    ("Mai_Tai 2.0", "Mai_Tai 2.0"),
    ("Mai-Tai", "Mai-Tai"),
    ("Gin  &  Tonic", "Gin Tonic"),
])
def test_clean_recipe_name(name, cleaned):
    assert clean_recipe_name(name) == cleaned
    assert recipe_file_name(name) == cleaned + ".yaml"


@pytest.mark.parametrize("name", ["Hey!", "AC/DC", "Grüne Fee", "  Space  ", "../../evil"])
def test_saved_recipe_reloads_with_the_name_it_shows(dirs, name):
    collection = RecipeCollection()
    recipe = make_recipe(name)
    assert collection.add(recipe)
    # the name in memory is the one the file gets, so a reload shows the same
    assert reload_names(collection) == [recipe.name]
    assert files(dirs["recipes"]) == [recipe.name + ".yaml"]
    # nothing written outside the recipes folder
    assert files(dirs["fixed"]) == [] and files(dirs["old"]) == []


@pytest.mark.parametrize("name", ["", "   ", "!!!", "/"])
def test_name_without_usable_characters_is_refused(dirs, name):
    collection = RecipeCollection()
    assert not collection.add(make_recipe(name))
    assert files(dirs["recipes"]) == []
    assert collection._recipes == []


def test_names_that_share_a_file_are_taken(dirs):
    collection = RecipeCollection()
    assert collection.add(make_recipe("Hey!", amount=4))
    assert collection.name_is_taken("Hey?")
    assert collection.name_is_taken("Hey")
    assert not collection.name_is_taken("Hey you")


def test_adding_a_name_that_shares_a_file_does_not_overwrite(dirs):
    collection = RecipeCollection()
    assert collection.add(make_recipe("Hey!", amount=4))
    assert not collection.add(make_recipe("Hey?", amount=9))
    recipe = load_recipe_from_file(str(dirs["recipes"]), "Hey.yaml")
    assert recipe.items[0].amount == 4
    assert len(collection._recipes) == 1


def test_fixed_recipe_names_are_taken(dirs):
    (dirs["fixed"] / "Mojito.yaml").write_text(make_recipe("Mojito").to_yaml(), encoding="utf-8")
    collection = RecipeCollection()
    collection.load()
    assert collection.name_is_taken("Mojito")
    assert not collection.add(make_recipe("Mojito"))
    assert files(dirs["recipes"]) == []


def test_a_recipe_does_not_block_its_own_name(dirs):
    collection = RecipeCollection()
    recipe = make_recipe("Hey")
    collection.add(recipe)
    assert not collection.name_is_taken("Hey", ignore=recipe)


def test_rename_moves_the_old_file_away(dirs):
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    collection.load()
    original = collection._recipes[0]
    # what the edit screen does (recipe_new_or_edit.py)
    renamed = original.copy()
    renamed.name = "Neu!"
    collection.remove(original)
    assert collection.add(renamed)
    assert files(dirs["recipes"]) == ["Neu.yaml"]
    assert files(dirs["old"]) == ["Alt_001.yaml"]
    assert reload_names(collection) == ["Neu"]


def test_removing_a_hand_made_file_moves_exactly_that_file(dirs):
    # a file name the app would not create itself
    (dirs["recipes"] / "Mai-Tai & Co.yaml").write_text(make_recipe("x").to_yaml(), encoding="utf-8")
    collection = RecipeCollection()
    collection.load()
    recipe = collection._recipes[0]
    assert recipe.name == "Mai-Tai & Co"
    collection.remove(recipe)
    assert files(dirs["recipes"]) == []
    assert files(dirs["old"]) == ["Mai-Tai & Co_001.yaml"]


def test_editing_a_hand_made_file_keeps_no_copy_behind(dirs):
    (dirs["recipes"] / "Mai-Tai & Co.yaml").write_text(make_recipe("x").to_yaml(), encoding="utf-8")
    collection = RecipeCollection()
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.items[0] = RecipeItem(edited.items[0].ingredient, 6)
    collection.remove(original)
    assert collection.add(edited)
    assert files(dirs["recipes"]) == ["Mai-Tai Co.yaml"]
    assert reload_names(collection) == ["Mai-Tai Co"]


def test_delete_keeps_every_old_version(dirs):
    collection = RecipeCollection()
    for amount in (2, 3):
        collection.add(make_recipe("Mojito", amount))
        collection.load()
        collection.remove(collection._recipes[0])
    assert files(dirs["recipes"]) == []
    assert files(dirs["old"]) == ["Mojito_001.yaml", "Mojito_002.yaml"]
    assert reload_names(collection) == []


def test_fixed_recipe_cannot_be_saved_or_deleted(dirs):
    path = dirs["fixed"] / "Mojito.yaml"
    content = make_recipe("Mojito").to_yaml()
    path.write_text(content, encoding="utf-8")
    collection = RecipeCollection()
    collection.load()
    fixed = collection._recipes[0]
    assert fixed.is_fixed
    fixed.items[0] = RecipeItem(fixed.items[0].ingredient, 9)
    assert not fixed.save(str(dirs["fixed"]))
    collection.remove(fixed)
    assert path.read_text(encoding="utf-8") == content
    assert files(dirs["old"]) == []
    assert reload_names(collection) == ["Mojito"]


# --- round trip with generated recipes ---

TEXT = st.text(st.characters(blacklist_categories=("Cs",)), max_size=40)
NAMES = TEXT.map(clean_recipe_name).filter(bool)
RECIPES = st.builds(
    lambda name, created, pre, post, items: _recipe(name, created, pre, post, items),
    NAMES,
    st.datetimes(datetime(1970, 1, 1), datetime(2100, 1, 1)),
    TEXT, TEXT,
    st.lists(st.builds(RecipeItem, st.sampled_from(get_all_ingredients()),
                       st.integers(1, 30) | st.floats(0.5, 30, allow_nan=False)),
             min_size=1, max_size=10),
)


def _recipe(name, created, pre, post, items):
    recipe = Recipe()
    recipe.name, recipe.created = name, created
    recipe.pre_instruction, recipe.post_instruction = pre, post
    recipe.items = items
    return recipe


@given(RECIPES)
def test_recipe_round_trip(tmp_path_factory, recipe):
    folder = tmp_path_factory.mktemp("roundtrip")
    assert recipe.save(str(folder))
    loaded = load_recipe_from_file(str(folder), recipe_file_name(recipe.name))
    assert loaded is not None
    assert loaded.name == recipe.name
    assert loaded.created == recipe.created
    assert loaded.pre_instruction == recipe.pre_instruction
    assert loaded.post_instruction == recipe.post_instruction
    assert [(i.ingredient, i.amount) for i in loaded.items] == \
        [(i.ingredient, i.amount) for i in recipe.items]


# --- replacing an edited recipe (B-034) -------------------------------------------

def test_replace_keeps_the_name(dirs):
    collection = RecipeCollection()
    collection.add(make_recipe("Mojito", 4))
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.items[0] = RecipeItem(edited.items[0].ingredient, 6)
    assert collection.replace(original, edited)
    assert files(dirs["recipes"]) == ["Mojito.yaml"]
    assert files(dirs["old"]) == ["Mojito_001.yaml"]
    assert load_recipe_from_file(str(dirs["recipes"]), "Mojito.yaml").items[0].amount == 6
    assert collection._recipes == [edited]


def test_replace_renames(dirs):
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = "Neu!"
    assert collection.replace(original, edited)
    assert files(dirs["recipes"]) == ["Neu.yaml"]
    assert files(dirs["old"]) == ["Alt_001.yaml"]
    assert reload_names(collection) == ["Neu"]


def test_replace_refuses_a_taken_name(dirs):
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    collection.add(make_recipe("Hey"))
    collection.load()
    original = next(r for r in collection._recipes if r.name == "Alt")
    edited = original.copy()
    edited.name = "Hey?"
    assert not collection.replace(original, edited)
    assert files(dirs["recipes"]) == ["Alt.yaml", "Hey.yaml"]
    assert files(dirs["old"]) == []


def test_failed_save_keeps_the_original(dirs, monkeypatch):
    collection = RecipeCollection()
    collection.add(make_recipe("Mojito", 4))
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.items[0] = RecipeItem(edited.items[0].ingredient, 6)
    monkeypatch.setattr(Recipe, "save", lambda self, folder=None: False)
    assert not collection.replace(original, edited)
    # the original is untouched, in the folder and in the list
    assert files(dirs["recipes"]) == ["Mojito.yaml"]
    assert files(dirs["old"]) == []
    assert load_recipe_from_file(str(dirs["recipes"]), "Mojito.yaml").items[0].amount == 4
    assert collection._recipes == [original]


@pytest.mark.parametrize("new_name", ["Mojito", "Neu"])
def test_failed_swap_keeps_the_original(dirs, monkeypatch, new_name):
    # the last step (moving the saved file into place) fails
    collection = RecipeCollection()
    collection.add(make_recipe("Mojito", 4))
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = new_name
    edited.items[0] = RecipeItem(edited.items[0].ingredient, 6)

    def fail(*_args):
        raise OSError("disk gone")
    monkeypatch.setattr(recipe_collection.os, "replace", fail)
    assert not collection.replace(original, edited)
    assert files(dirs["recipes"]) == ["Mojito.yaml"]
    assert load_recipe_from_file(str(dirs["recipes"]), "Mojito.yaml").items[0].amount == 4
    assert collection._recipes == [original]


def test_the_list_shows_the_newest_recipe_first(dirs):
    collection = RecipeCollection()
    for day, name in [(1, "Alt"), (3, "Neu"), (2, "Mittel")]:
        recipe = make_recipe(name)
        recipe.created = datetime(2026, 1, day)
        collection._recipes.append(recipe)
    collection.filter.only_available = False
    ports, config = PortConfiguration(load_on_init=False), BarBotConfig(load_on_init=False)
    names = [r.name for r in collection.get_filtered(ports, config)]
    assert names == ["Neu", "Mittel", "Alt"]
    oldest_first = RecipeFilter(only_available=False, descending=False)
    assert [r.name for r in collection.get_filtered(ports, config, oldest_first)] == ["Alt", "Mittel", "Neu"]


def test_a_copy_keeps_the_instructions():
    recipe = make_recipe("Hey")
    recipe.pre_instruction = "Glas kühlen"
    recipe.post_instruction = "Umrühren"
    copy = recipe.copy()
    assert (copy.name, copy.pre_instruction, copy.post_instruction) == ("Hey", "Glas kühlen", "Umrühren")
    assert [(i.ingredient, i.amount) for i in copy.items] == [(i.ingredient, i.amount) for i in recipe.items]


def test_a_recipe_that_cannot_be_written_is_not_saved(tmp_path):
    recipe = make_recipe("Hey")
    assert recipe.save(str(tmp_path / "missing")) is False
    assert recipe.filename is None
    assert recipe.save(str(tmp_path)) is True
    assert recipe.filename == "Hey.yaml"


def test_a_name_without_usable_characters_is_not_saved(tmp_path):
    recipe = make_recipe("?!")
    assert recipe.save(str(tmp_path)) is False
    assert files(tmp_path) == []


def test_a_recipe_is_saved_in_the_recipes_folder_by_default(tmp_path, monkeypatch):
    from barbot.logic.config import directories
    monkeypatch.setattr(directories, "recipes_directory", str(tmp_path))
    assert make_recipe("Hey").save() is True
    assert files(tmp_path) == ["Hey.yaml"]


def test_the_filter_checks_every_recipe(dirs):
    collection = RecipeCollection()
    juice = get_ingredient_by_identifier("saft zitrone")
    for day, name, ingredient in [(1, "Gin 1", None), (2, "Saft 1", juice), (3, "Gin 2", None), (4, "Saft 2", juice)]:
        recipe = make_recipe(name)
        if ingredient is not None:
            recipe.items = [RecipeItem(ingredient, 4)]
        recipe.created = datetime(2026, 1, day)
        collection._recipes.append(recipe)
    ports, config = PortConfiguration(load_on_init=False), BarBotConfig(load_on_init=False)

    def names(**options):
        recipe_filter = RecipeFilter(only_available=False, **options)
        return [r.name for r in collection.get_filtered(ports, config, recipe_filter)]
    assert names(show_alcoholic=False) == ["Saft 1", "Saft 2"]
    assert names(show_non_acloholic=False) == ["Gin 1", "Gin 2"]


# --- found by mutation testing (B-048) -------------------------------------------

def test_replace_refuses_the_name_of_a_fixed_recipe(dirs):
    """Taken by a recipe in the list, though no file in the recipes folder has it"""
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    fixed = make_recipe("Klassiker")
    fixed.is_fixed = True
    collection._recipes.append(fixed)
    original = next(r for r in collection._recipes if r.name == "Alt")
    edited = original.copy()
    edited.name = "Klassiker"
    assert not collection.replace(original, edited)
    assert files(dirs["recipes"]) == ["Alt.yaml"]


def test_replace_refuses_the_name_of_a_file_not_in_the_list(dirs):
    """A file in the recipes folder that isn't loaded (e.g. invalid) is not overwritten"""
    (dirs["recipes"] / "Kaputt.yaml").write_text("nicht: gültig\n", encoding="utf-8")
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = "Kaputt"
    assert not collection.replace(original, edited)
    assert (dirs["recipes"] / "Kaputt.yaml").read_text(encoding="utf-8") == "nicht: gültig\n"


def test_replace_saves_next_to_the_recipes_and_cleans_up(dirs, monkeypatch):
    """The edited recipe is saved into a folder inside the recipes folder (so the
    swap is a rename on the same drive), and that folder is gone afterwards"""
    collection = RecipeCollection()
    collection.add(make_recipe("Mojito"))
    original = collection._recipes[0]
    edited = original.copy()
    folders = []
    save = Recipe.save

    def recording_save(self, folder=None):
        folders.append(folder)
        return save(self, folder)
    monkeypatch.setattr(Recipe, "save", recording_save)
    assert collection.replace(original, edited)
    assert len(folders) == 1
    assert os.path.dirname(folders[0]) == str(dirs["recipes"])
    assert not os.path.exists(folders[0])
    assert files(dirs["recipes"]) == ["Mojito.yaml"]


def test_a_failed_swap_leaves_no_copy_and_no_folder_behind(dirs, monkeypatch):
    collection = RecipeCollection()
    collection.add(make_recipe("Mojito", 4))
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = "Neu"

    def fail(*_args):
        raise OSError("disk gone")
    monkeypatch.setattr(recipe_collection.os, "replace", fail)
    assert not collection.replace(original, edited)
    assert files(dirs["old"]) == []
    assert files(dirs["recipes"]) == ["Mojito.yaml"]


def test_load_reads_every_file_after_one_it_skips(dirs, monkeypatch):
    """Files that aren't recipes are skipped, the rest is still read"""
    for folder in (dirs["recipes"], dirs["fixed"]):
        (folder / "notes.txt").write_text("keine Rezepte\n", encoding="utf-8")
    make_recipe("Eigenes").save(str(dirs["recipes"]))
    make_recipe("Fest").save(str(dirs["fixed"]))
    listdir = os.listdir
    # the skipped file comes first, whatever order the drive gives
    monkeypatch.setattr(recipe_collection.os, "listdir",
                        lambda folder: sorted(listdir(folder), key=lambda name: name.endswith(".yaml")))
    collection = RecipeCollection()
    collection.load()
    assert sorted((r.name, r.is_fixed) for r in collection._recipes) == [("Eigenes", False), ("Fest", True)]


def test_only_available_recipes_are_listed_whatever_their_order(dirs):
    collection = RecipeCollection()
    juice = get_ingredient_by_identifier("saft zitrone")
    for day, name, ingredient in [(1, "Gin 1", None), (2, "Saft", juice), (3, "Gin 2", None)]:
        recipe = make_recipe(name)
        if ingredient is not None:
            recipe.items = [RecipeItem(ingredient, 4)]
        recipe.created = datetime(2026, 1, day)
        collection._recipes.append(recipe)
    ports, config = PortConfiguration(load_on_init=False), BarBotConfig(load_on_init=False)
    ports.update({0: get_ingredient_by_identifier("gin")})
    recipe_filter = RecipeFilter(only_available=True)
    for order in (collection._recipes[:], collection._recipes[::-1]):
        collection._recipes = order
        assert [r.name for r in collection.get_filtered(ports, config, recipe_filter)] == ["Gin 1", "Gin 2"]


def test_a_recipe_is_available_only_with_every_ingredient():
    gin = get_ingredient_by_identifier("gin")
    juice = get_ingredient_by_identifier("saft zitrone")
    ports, config = PortConfiguration(load_on_init=False), BarBotConfig(load_on_init=False)
    ports.update({0: gin})
    recipe = make_recipe("Hey")
    assert recipe.is_available(ports, config)
    for items in ([gin, juice], [juice, gin]):
        recipe.items = [RecipeItem(ingredient, 4) for ingredient in items]
        assert not recipe.is_available(ports, config)
    recipe.items = []
    assert recipe.is_available(ports, config)


def test_replace_refuses_a_name_without_usable_characters(dirs):
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = "?!"
    assert collection.replace(original, edited) is False
    assert files(dirs["recipes"]) == ["Alt.yaml"]


def test_replace_remembers_the_new_file(dirs):
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = "Neu"
    assert collection.replace(original, edited)
    assert edited.filename == "Neu.yaml"


def test_replace_finds_the_file_of_a_recipe_by_its_name(dirs):
    """A recipe that doesn't know its file (filename None) uses its name's file"""
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    original = collection._recipes[0]
    original.filename = None
    edited = original.copy()
    edited.name = "Neu"
    assert collection.replace(original, edited)
    assert files(dirs["recipes"]) == ["Neu.yaml"]
    assert files(dirs["old"]) == ["Alt_001.yaml"]


def test_a_failed_swap_without_an_original_file(dirs, monkeypatch):
    """The original's file was removed by hand: nothing to archive, nothing to clean up"""
    collection = RecipeCollection()
    collection.add(make_recipe("Alt"))
    original = collection._recipes[0]
    os.remove(dirs["recipes"] / "Alt.yaml")
    edited = original.copy()

    def fail(*_args):
        raise OSError("disk gone")
    monkeypatch.setattr(recipe_collection.os, "replace", fail)
    assert collection.replace(original, edited) is False
    assert files(dirs["recipes"]) == []
    assert files(dirs["old"]) == []


def test_add_fails_when_saving_fails(dirs, monkeypatch):
    collection = RecipeCollection()
    monkeypatch.setattr(Recipe, "save", lambda self, folder=None: False)
    assert collection.add(make_recipe("Neu")) is False
    assert collection._recipes == []


def test_equal_recipes():
    gin = get_ingredient_by_identifier("gin")
    stir = get_ingredient_by_identifier("ruehren")
    recipe = make_recipe("Hey")
    recipe.items = [RecipeItem(stir, 5), RecipeItem(gin, 4)]
    other = recipe.copy()
    assert recipe.equal_to(other)
    # the stirring time doesn't count
    other.items[0] = RecipeItem(stir, 9)
    assert recipe.equal_to(other)
    # but what comes after it does
    other.items[1] = RecipeItem(gin, 5)
    assert not recipe.equal_to(other)
    other.items[1] = RecipeItem(get_ingredient_by_identifier("saft zitrone"), 4)
    assert not recipe.equal_to(other)
    other.items[1] = RecipeItem(gin, 4)
    other.items.append(RecipeItem(gin, 1))
    assert not recipe.equal_to(other)
    assert not other.equal_to(recipe)
