"""Top-ups: drinks poured by hand after mixing, a field of the recipe (B-050)"""
import pytest

from barbot.logic.config import get_all_top_ups, get_ingredient_by_identifier, get_top_up
from barbot.logic.recipes.recipe import Recipe, RecipeItem, load_recipe_from_file, load_recipe_from_yaml

GIN = get_ingredient_by_identifier("gin")
RECIPE = "created: 2020-01-01 00:00:00\nitems:\n- amount: 4\n  ingredient: gin\n"


def gin_recipe(top_up=None, post_instruction=""):
    recipe = Recipe()
    recipe.name = "Gin Cola"
    recipe.items = [RecipeItem(GIN, 4)]
    recipe.top_up = top_up
    recipe.post_instruction = post_instruction
    return recipe


def test_top_ups_are_found_by_identifier():
    identifiers = [top_up.identifier for top_up in get_all_top_ups()]
    assert len(identifiers) == len(set(identifiers))
    assert get_top_up("cola").name == "Cola"
    assert get_top_up("rum") is None
    assert get_top_up("cola").instruction == "Mit Cola auffüllen"


def test_the_top_up_is_saved_and_loaded(tmp_path):
    recipe = gin_recipe(get_top_up("ginger ale"))
    assert "top_up: ginger ale" in recipe.to_yaml()
    assert recipe.save(str(tmp_path))
    loaded = load_recipe_from_file(str(tmp_path), "Gin Cola.yaml")
    assert loaded.top_up is get_top_up("ginger ale")
    assert loaded.equal_to(recipe)


def test_a_recipe_without_top_up_has_no_field():
    assert "top_up" not in gin_recipe().to_yaml()
    assert load_recipe_from_yaml(RECIPE, "Gin").top_up is None
    assert load_recipe_from_yaml(RECIPE + "top_up: ''\n", "Gin").top_up is None


@pytest.mark.parametrize("value", ["rum", "42", "[cola]"])
def test_an_unknown_top_up_makes_the_recipe_invalid(value):
    assert load_recipe_from_yaml(RECIPE + f"top_up: {value}\n", "Gin") is None


@pytest.mark.parametrize("text,identifier", [
    ("Mit Cola auffüllen", "cola"),
    ("mit sprite auffuellen.", "sprite"),
    ("  Mit Ginger Ale auffüllen ", "ginger ale"),
    ("Mit Soda auffüllen", "sprudelwasser"),
    ("Mit Tonic auffüllen", "tonic water"),
])
def test_old_top_up_texts_become_the_field(text, identifier):
    recipe = load_recipe_from_yaml(RECIPE + f"post_instruction: '{text}'\n", "Gin")
    assert recipe.top_up is get_top_up(identifier)
    assert recipe.post_instruction == ""


@pytest.mark.parametrize("text", ["Mit Kokosmilch auffüllen", "Glasrand vorher mit Salz versehen"])
def test_other_texts_stay_texts(text):
    recipe = load_recipe_from_yaml(RECIPE + f"post_instruction: '{text}'\n", "Gin")
    assert recipe.top_up is None
    assert recipe.post_instruction == text


def test_the_field_wins_over_the_text():
    recipe = load_recipe_from_yaml(
        RECIPE + "top_up: cola\npost_instruction: 'Mit Sprite auffüllen'\n", "Gin")
    assert recipe.top_up is get_top_up("cola")
    assert recipe.post_instruction == "Mit Sprite auffüllen"


def test_top_up_counts_when_comparing_and_copying():
    cola = gin_recipe(get_top_up("cola"))
    assert cola.copy().top_up is get_top_up("cola")
    assert cola.equal_to(cola.copy())
    assert not cola.equal_to(gin_recipe())
    assert not cola.equal_to(gin_recipe(get_top_up("sprite")))


def test_instructions_after_mixing_name_the_top_up_first():
    assert gin_recipe().instructions_after_mixing == []
    assert gin_recipe(post_instruction="Mit Minze").instructions_after_mixing == ["Mit Minze"]
    assert gin_recipe(get_top_up("cola"), "Mit Minze").instructions_after_mixing == \
        ["Mit Cola auffüllen", "Mit Minze"]
