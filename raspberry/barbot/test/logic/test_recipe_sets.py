"""Recipe sets: set files, choosing the ports for a set, set recipes in the collection (B-049)"""
import logging
from datetime import datetime

import pytest

from barbot.logic.config import PortConfiguration, get_ingredient_by_identifier
from barbot.logic.config.port_config import PORT_COUNT
from barbot.logic.recipes import recipe_collection
from barbot.logic.recipes.recipe import Recipe, RecipeItem
from barbot.logic.recipes.recipe_collection import RecipeCollection
from barbot.logic.recipes.recipe_set import (
    DEFAULT_RECIPE_SET, PortSwap, RecipeSet, active_recipe_set, get_recipe_set, get_recipe_sets,
    load_recipe_set, plan_ports, port_swaps,
)

GIN, VODKA, RUM, ORANGE, LIME = (get_ingredient_by_identifier(i) for i in
                                 ("gin", "vodka", "rum weiss", "saft orange", "saft limette"))


def write_set(root, identifier, text):
    folder = root / identifier
    folder.mkdir()
    (folder / "set.yaml").write_text(text, encoding="utf-8")
    return folder


# --- set files -------------------------------------------------------------------

def test_a_set_file_is_loaded(tmp_path):
    folder = write_set(tmp_path, "mein-set", "name: Mein Set\ndescription: Für mich\n"
                                             "by_hand: Cola\npumps:\n- gin\n- vodka\n")
    recipe_set = load_recipe_set(str(folder))
    assert recipe_set == RecipeSet("mein-set", "Mein Set", "Für mich", "Cola", [GIN, VODKA], str(folder))


def test_name_and_texts_are_optional(tmp_path):
    folder = write_set(tmp_path, "kurz", "pumps: [gin]\n")
    recipe_set = load_recipe_set(str(folder))
    assert (recipe_set.name, recipe_set.description, recipe_set.by_hand) == ("kurz", "", "")


@pytest.mark.parametrize("text", [
    "- gin\n",                                   # not a mapping
    "name: X\n",                                 # no pumps
    "pumps: []\n",                               # no pumps
    "pumps: gin\n",                              # not a list
    "pumps: [gin, gin]\n",                       # twice
    "pumps: [gin, sekt]\n",                      # unknown
    "pumps: [gin, 3]\n",                         # not text
    "name: [X]\npumps: [gin]\n",                 # name not text
    "pumps: [" + ", ".join(["gin"] * (PORT_COUNT + 1)) + "]\n",  # too many
    "name: X: Y\npumps: [gin]\n",                # broken YAML
])
def test_an_invalid_set_file_is_skipped_with_a_warning(tmp_path, caplog, text):
    folder = write_set(tmp_path, "kaputt", text)
    with caplog.at_level(logging.WARNING):
        assert load_recipe_set(str(folder)) is None
    assert "kaputt" in caplog.text


def test_a_folder_without_set_file_is_skipped(tmp_path):
    (tmp_path / "leer").mkdir()
    assert load_recipe_set(str(tmp_path / "leer")) is None


def test_sets_are_listed_default_first_then_by_name(tmp_path):
    write_set(tmp_path, "b-set", "name: Zitrus\npumps: [gin]\n")
    write_set(tmp_path, "a-set", "name: Beeren\npumps: [gin]\n")
    write_set(tmp_path, DEFAULT_RECIPE_SET, "name: Standard\npumps: [gin]\n")
    write_set(tmp_path, "kaputt", "pumps: []\n")
    (tmp_path / "notes.txt").write_text("", encoding="utf-8")
    assert [s.identifier for s in get_recipe_sets(tmp_path)] == [DEFAULT_RECIPE_SET, "a-set", "b-set"]
    assert get_recipe_set("a-set", tmp_path).name == "Beeren"
    assert get_recipe_set("kaputt", tmp_path) is None


def test_no_sets_without_the_folder(tmp_path):
    assert get_recipe_sets(tmp_path / "missing") == []


def test_the_shipped_sets_are_found():
    sets = get_recipe_sets()
    assert sets[0].identifier == DEFAULT_RECIPE_SET
    assert len(sets) >= 6


def test_an_unknown_set_falls_back_to_the_default(tmp_path, caplog):
    write_set(tmp_path, DEFAULT_RECIPE_SET, "pumps: [gin]\n")
    write_set(tmp_path, "party-set", "pumps: [vodka]\n")
    assert active_recipe_set("party-set", tmp_path).identifier == "party-set"
    with caplog.at_level(logging.WARNING):
        assert active_recipe_set("weg-set", tmp_path).identifier == DEFAULT_RECIPE_SET
    assert "weg-set" in caplog.text


def test_no_active_set_without_the_default(tmp_path):
    assert active_recipe_set("weg-set", tmp_path) is None


# --- ports -----------------------------------------------------------------------

def ports_with(mapping) -> PortConfiguration:
    ports = PortConfiguration(load_on_init=False)
    ports.update(mapping)
    return ports


def test_shared_ingredients_stay_on_their_ports():
    ports = ports_with({0: GIN, 3: VODKA, 5: ORANGE})
    recipe_set = RecipeSet("s", "S", "", "", [VODKA, RUM, LIME, ORANGE])
    plan = plan_ports(ports, recipe_set)
    assert plan[3] == VODKA and plan[5] == ORANGE
    # the new ones go on the freed and empty ports, lowest first
    assert plan[0] == RUM and plan[1] == LIME
    assert sorted(i.identifier for i in plan.values() if i is not None) == sorted(
        i.identifier for i in recipe_set.pumps)
    assert set(plan) == set(range(PORT_COUNT))
    assert port_swaps(ports, plan) == [
        PortSwap(0, GIN, RUM), PortSwap(1, None, LIME),
    ]


def test_ingredients_the_set_does_not_use_are_removed():
    ports = ports_with({0: GIN, 1: VODKA, 2: RUM})
    plan = plan_ports(ports, RecipeSet("s", "S", "", "", [RUM]))
    assert plan == {**{p: None for p in range(PORT_COUNT)}, 2: RUM}
    assert port_swaps(ports, plan) == [PortSwap(0, GIN, None), PortSwap(1, VODKA, None)]


def test_a_full_set_fills_every_port():
    pumps = [i for i in (get_ingredient_by_identifier(x) for x in (
        "gin", "vodka", "rum weiss", "rum braun", "tequila", "tripple sec", "saft orange",
        "saft ananas", "saft limette", "saft zitrone", "sirup grenadine", "sirup zucker"))]
    ports = ports_with({p: ingredient for p, ingredient in enumerate(reversed(pumps))})
    plan = plan_ports(ports, RecipeSet("s", "S", "", "", pumps))
    assert port_swaps(ports, plan) == []


# --- set recipes in the collection -----------------------------------------------

@pytest.fixture(name="dirs")
def fixture_dirs(tmp_path, monkeypatch):
    folders = {name: tmp_path / name for name in ("recipes", "set", "old")}
    for folder in folders.values():
        folder.mkdir()
    (folders["set"] / "set.yaml").write_text("pumps: [gin]\n", encoding="utf-8")
    monkeypatch.setattr(recipe_collection, "recipes_directory", str(folders["recipes"]))
    monkeypatch.setattr(recipe_collection, "old_recipes_directory", str(folders["old"]))
    return folders


def make_recipe(name: str, amount: int = 4) -> Recipe:
    recipe = Recipe()
    recipe.name = name
    recipe.created = datetime(2024, 5, 17, 10, 59, 49)
    recipe.items = [RecipeItem(GIN, amount)]
    return recipe


def listed(collection):
    return sorted((r.name, r.is_fixed, r.items[0].amount) for r in collection._recipes)


def test_set_recipes_are_read_only_and_the_set_file_is_no_recipe(dirs):
    make_recipe("Fizz").save(str(dirs["set"]))
    make_recipe("Eigen").save(str(dirs["recipes"]))
    collection = RecipeCollection(str(dirs["set"]))
    collection.load()
    assert listed(collection) == [("Eigen", False, 4), ("Fizz", True, 4)]


def test_no_set_recipes_without_a_set_or_its_folder(dirs):
    make_recipe("Eigen").save(str(dirs["recipes"]))
    for set_directory in (None, str(dirs["set"] / "missing")):
        collection = RecipeCollection(set_directory)
        collection.load()
        assert listed(collection) == [("Eigen", False, 4)]


def test_a_user_recipe_hides_the_set_recipe_of_the_same_name(dirs):
    make_recipe("Fizz").save(str(dirs["set"]))
    make_recipe("Fizz", 6).save(str(dirs["recipes"]))
    collection = RecipeCollection(str(dirs["set"]))
    collection.load()
    assert listed(collection) == [("Fizz", False, 6)]


def test_saving_a_changed_set_recipe_makes_it_the_users_own(dirs):
    make_recipe("Fizz").save(str(dirs["set"]))
    collection = RecipeCollection(str(dirs["set"]))
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.items[0] = RecipeItem(GIN, 6)
    assert collection.replace(original, edited)
    assert listed(collection) == [("Fizz", False, 6)]
    assert sorted(p.name for p in dirs["recipes"].iterdir()) == ["Fizz.yaml"]
    assert (dirs["set"] / "Fizz.yaml").is_file()
    collection.load()
    assert listed(collection) == [("Fizz", False, 6)]


def test_removing_the_own_version_shows_the_set_recipe_again(dirs):
    make_recipe("Fizz").save(str(dirs["set"]))
    make_recipe("Sour").save(str(dirs["set"]))
    make_recipe("Fizz", 6).save(str(dirs["recipes"]))
    collection = RecipeCollection(str(dirs["set"]))
    collection.load()
    collection.remove(next(r for r in collection._recipes if not r.is_fixed))
    assert listed(collection) == [("Fizz", True, 4), ("Sour", True, 4)]


def test_renaming_the_own_version_shows_the_set_recipe_again(dirs):
    make_recipe("Fizz").save(str(dirs["set"]))
    make_recipe("Fizz", 6).save(str(dirs["recipes"]))
    collection = RecipeCollection(str(dirs["set"]))
    collection.load()
    original = collection._recipes[0]
    edited = original.copy()
    edited.name = "Mein Fizz"
    assert collection.replace(original, edited)
    assert listed(collection) == [("Fizz", True, 4), ("Mein Fizz", False, 6)]


def test_a_set_recipe_saved_under_another_name_stays_listed(dirs):
    make_recipe("Fizz").save(str(dirs["set"]))
    collection = RecipeCollection(str(dirs["set"]))
    collection.load()
    edited = collection._recipes[0].copy()
    edited.name = "Mein Fizz"
    assert collection.replace(collection._recipes[0], edited)
    assert listed(collection) == [("Fizz", True, 4), ("Mein Fizz", False, 4)]
