"""Loading recipe files from disk: malformed files must be skipped, never crash."""
import logging
from datetime import datetime
from pathlib import Path

import pytest

from barbot.logic.config import BarBotConfig, PortConfiguration
from barbot.logic.config.ingredients import Stir, get_all_ingredients
from barbot.logic.config.port_config import PORT_COUNT
from barbot.logic.recipes import recipe_collection
from barbot.logic.recipes.recipe import RecipeFilter, load_recipe_from_file
from barbot.logic.recipes.recipe_collection import RecipeCollection

RECIPE_COLLECTIONS = Path(__file__).parents[3] / "recipe-collections"
SHIPPED_RECIPES = sorted(RECIPE_COLLECTIONS.glob("*/*.yaml"))

VALID_RECIPE = """created: 2020-01-01 00:29:41
post_instruction: "Mit Soda auffüllen"
items:
- amount: 5.0
  ingredient: gin
- amount: 2.0
  ingredient: ruehren
"""

MALFORMED_RECIPES = {
    "missing_created": "items:\n- amount: 2\n  ingredient: gin\n",
    "created_not_a_date": "created: gestern\nitems:\n- amount: 2\n  ingredient: gin\n",
    "created_impossible_date": "created: 24-13-45 10:00:00\nitems:\n- amount: 2\n  ingredient: gin\n",
    "missing_items": "created: 2020-01-01 00:00:00\n",
    "items_not_a_list": "created: 2020-01-01 00:00:00\nitems: gin\n",
    "item_not_a_mapping": "created: 2020-01-01 00:00:00\nitems:\n- gin\n",
    "item_missing_amount": "created: 2020-01-01 00:00:00\nitems:\n- ingredient: gin\n",
    "item_missing_ingredient": "created: 2020-01-01 00:00:00\nitems:\n- amount: 2\n",
    "amount_not_a_number": "created: 2020-01-01 00:00:00\nitems:\n- amount: viel\n  ingredient: gin\n",
    "amount_not_positive": "created: 2020-01-01 00:00:00\nitems:\n- amount: -2\n  ingredient: gin\n",
    "unknown_ingredient": "created: 2020-01-01 00:00:00\nitems:\n- amount: 2\n  ingredient: whisky\n",
    "broken_yaml": "created: 2020-01-01 00:00:00\nitems: [\n",
    "empty_file": "",
    "top_level_list": "- created: 2020-01-01 00:00:00\n",
    "top_level_scalar": "just some text\n",
}


def write(folder: Path, filename: str, content) -> None:
    path = folder / filename
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")


def test_valid_recipe_loads(tmp_path):
    write(tmp_path, "Gin Fizz.yaml", VALID_RECIPE)
    recipe = load_recipe_from_file(str(tmp_path), "Gin Fizz.yaml")
    assert recipe is not None
    assert recipe.name == "Gin Fizz"
    assert recipe.post_instruction == "Mit Soda auffüllen"
    assert [item.ingredient.identifier for item in recipe.items] == ["gin", "ruehren"]


@pytest.mark.parametrize("created", ["2020-01-01", "'2020-01-01 10:30:00'", "2020-01-01 10:30:00"])
def test_created_accepts_dates_and_iso_text(tmp_path, created):
    write(tmp_path, "Dated.yaml", f"created: {created}\nitems:\n- amount: 2\n  ingredient: gin\n")
    recipe = load_recipe_from_file(str(tmp_path), "Dated.yaml")
    assert recipe is not None
    assert isinstance(recipe.created, datetime)
    assert (recipe.created.year, recipe.created.month, recipe.created.day) == (2020, 1, 1)


TWO_DIGIT_RECIPE = "created: 24-05-17 10:59:49\nitems:\n- amount: 2\n  ingredient: gin\n"


@pytest.mark.parametrize("created, expected", [
    ("24-05-17 10:59:49", datetime(2024, 5, 17, 10, 59, 49)),
    ("24-05-17 10:59", datetime(2024, 5, 17, 10, 59)),
    ("24-05-17", datetime(2024, 5, 17)),
])
def test_created_accepts_two_digit_years(tmp_path, created, expected):
    write(tmp_path, "Short.yaml", f"created: {created}\nitems:\n- amount: 2\n  ingredient: gin\n")
    recipe = load_recipe_from_file(str(tmp_path), "Short.yaml")
    assert recipe is not None
    assert recipe.created == expected


def test_text_date_is_not_rewritten_by_default(tmp_path):
    write(tmp_path, "Short.yaml", TWO_DIGIT_RECIPE)
    assert load_recipe_from_file(str(tmp_path), "Short.yaml") is not None
    assert (tmp_path / "Short.yaml").read_text(encoding="utf-8") == TWO_DIGIT_RECIPE


@pytest.mark.parametrize("created", ["24-05-17 10:59:49", "'2024-05-17 10:59:49'"])
def test_text_date_is_rewritten_with_four_digits(tmp_path, caplog, created):
    content = f"created: {created}\npost_instruction: Mit Eis\nitems:\n- amount: 2\n  ingredient: gin\n"
    write(tmp_path, "Short.yaml", content)
    with caplog.at_level(logging.INFO):
        recipe = load_recipe_from_file(str(tmp_path), "Short.yaml", fix_date_format=True)
    assert recipe.created == datetime(2024, 5, 17, 10, 59, 49)
    assert (tmp_path / "Short.yaml").read_text(encoding="utf-8") == \
        "created: 2024-05-17 10:59:49\npost_instruction: Mit Eis\nitems:\n- amount: 2\n  ingredient: gin\n"
    assert "Short" in caplog.text
    # the corrected file is a real yaml timestamp now
    again = load_recipe_from_file(str(tmp_path), "Short.yaml")
    assert again.created == recipe.created and again.equal_to(recipe)


def test_proper_dates_are_left_alone(tmp_path):
    write(tmp_path, "Good.yaml", VALID_RECIPE)
    load_recipe_from_file(str(tmp_path), "Good.yaml", fix_date_format=True)
    assert (tmp_path / "Good.yaml").read_text(encoding="utf-8") == VALID_RECIPE


def test_collection_fixes_user_recipes_but_not_fixed_recipes(tmp_path, monkeypatch):
    user_folder = tmp_path / "recipes"
    fixed_folder = tmp_path / "fixed_recipes"
    user_folder.mkdir()
    fixed_folder.mkdir()
    write(user_folder, "Mine.yaml", TWO_DIGIT_RECIPE)
    write(fixed_folder, "Fixed.yaml", TWO_DIGIT_RECIPE)
    monkeypatch.setattr(recipe_collection, "recipes_directory", str(user_folder))
    monkeypatch.setattr(recipe_collection, "fixed_recipes_directory", str(fixed_folder))

    collection = RecipeCollection()
    collection.load()

    assert len(collection._recipes) == 2
    assert (user_folder / "Mine.yaml").read_text(encoding="utf-8").startswith("created: 2024-05-17 10:59:49\n")
    assert (fixed_folder / "Fixed.yaml").read_text(encoding="utf-8") == TWO_DIGIT_RECIPE


def test_recipe_with_byte_order_mark_loads(tmp_path):
    write(tmp_path, "Bom.yaml", b"\xef\xbb\xbf" + VALID_RECIPE.encode("utf-8"))
    assert load_recipe_from_file(str(tmp_path), "Bom.yaml") is not None


@pytest.mark.parametrize("case", sorted(MALFORMED_RECIPES))
def test_malformed_recipe_is_skipped_with_warning(tmp_path, caplog, case):
    write(tmp_path, f"{case}.yaml", MALFORMED_RECIPES[case])
    with caplog.at_level(logging.WARNING):
        assert load_recipe_from_file(str(tmp_path), f"{case}.yaml") is None
    assert case in caplog.text, "the log must name the file that was skipped"


def test_recipe_that_is_not_utf8_is_skipped(tmp_path, caplog):
    write(tmp_path, "Latin1.yaml", VALID_RECIPE.encode("latin-1"))
    with caplog.at_level(logging.WARNING):
        assert load_recipe_from_file(str(tmp_path), "Latin1.yaml") is None
    assert "Latin1" in caplog.text


def test_missing_file_is_skipped(tmp_path):
    assert load_recipe_from_file(str(tmp_path), "Missing.yaml") is None


def test_collection_loads_good_recipes_next_to_broken_ones(tmp_path, monkeypatch):
    user_folder = tmp_path / "recipes"
    fixed_folder = tmp_path / "fixed_recipes"
    user_folder.mkdir()
    fixed_folder.mkdir()
    write(user_folder, "Good.yaml", VALID_RECIPE)
    for case, content in MALFORMED_RECIPES.items():
        write(user_folder, f"{case}.yaml", content)
    write(fixed_folder, "Fixed Good.yaml", VALID_RECIPE)
    write(fixed_folder, "Fixed Broken.yaml", MALFORMED_RECIPES["broken_yaml"])
    monkeypatch.setattr(recipe_collection, "recipes_directory", str(user_folder))
    monkeypatch.setattr(recipe_collection, "fixed_recipes_directory", str(fixed_folder))

    collection = RecipeCollection()
    collection.load()

    loaded = sorted((r.name, r.is_fixed) for r in collection._recipes)
    assert loaded == [("Fixed Good", True), ("Good", False)]


def test_shipped_recipes_are_found():
    assert len(SHIPPED_RECIPES) > 20


@pytest.mark.parametrize("path", SHIPPED_RECIPES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_shipped_recipes_load(path):
    assert load_recipe_from_file(str(path.parent), path.name) is not None


COLLECTIONS_WITH_PUMP_LIST = sorted(p.parent for p in RECIPE_COLLECTIONS.glob("*/README.md"))


def readme_pump_ingredients(folder: Path) -> set:
    """The ingredient identifiers a collection's README lists as `* identifier` lines"""
    lines = (folder / "README.md").read_text(encoding="utf-8").splitlines()
    return {line[2:].strip() for line in lines if line.startswith("* ")}


@pytest.mark.parametrize("folder", COLLECTIONS_WITH_PUMP_LIST, ids=lambda p: p.name)
def test_ingredient_set_fits_the_pumps(folder):
    """A collection with a README is an ingredient set: at most 12 pump ingredients,
    all known, and every recipe in it uses only those (and stirring)"""
    pumps = readme_pump_ingredients(folder)
    assert 0 < len(pumps) <= PORT_COUNT
    assert pumps <= {i.identifier for i in get_all_ingredients()}
    for path in sorted(folder.glob("*.yaml")):
        recipe = load_recipe_from_file(str(folder), path.name)
        used = {item.ingredient.identifier for item in recipe.items} - {Stir.identifier}
        assert used <= pumps, f"{path.name} needs {used - pumps}"


def test_all_shipped_recipes_can_be_listed_together():
    """Sorting by 'created' failed when one file had a date the loader kept as text"""
    collection = RecipeCollection()
    collection._recipes = [load_recipe_from_file(str(p.parent), p.name) for p in SHIPPED_RECIPES]
    listed = collection.get_filtered(PortConfiguration(load_on_init=False), BarBotConfig(),
                                     RecipeFilter(only_available=False))
    assert len(listed) == len(SHIPPED_RECIPES)
