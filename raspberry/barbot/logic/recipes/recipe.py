"""Recipe classes and functions"""

__all__ = [
    "RecipeSorting",
    "RecipeFilter",
    "RecipeItem",
    "Recipe",
    "load_recipe_from_yaml",
    "load_recipe_from_file",
    "clean_recipe_name",
    "recipe_file_name",
]

from enum import Enum, auto
import os
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import List, Optional
import yaml

from ..config import Ingredient, IngredientType, get_ingredient_by_identifier
from ..config import TopUp, get_top_up, get_all_top_ups
from ..config import directories
from ..config import BarBotConfig, PortConfiguration



class RecipeSorting(Enum):
    """Type of sorting for recipes"""
    NEWEST = auto()
    # TODO: Implement sorting by makes
    MAKES = auto()

@dataclass
class RecipeFilter:
    """Describes how the recipes should be filtered"""
    show_alcoholic: bool = True
    show_non_acloholic: bool = True
    sorting: RecipeSorting = RecipeSorting.NEWEST
    only_available: bool = True
    descending: bool = False


# characters a recipe name (and so its file name) may contain, besides
# letters and digits; anything else is dropped, so a name can't leave its folder
_NAME_EXTRA_CHARACTERS = " ._-"


def clean_recipe_name(name: str) -> str:
    """The name as the recipe's file can hold it: letters, digits and " ._-",
    runs of spaces collapsed, no spaces at the ends. Empty if nothing is left."""
    kept = "".join(c for c in name if c.isalnum() or c in _NAME_EXTRA_CHARACTERS)
    return " ".join(kept.split())


def recipe_file_name(name: str) -> str:
    """File name of the recipe with this name, e.g. 'Hey!' -> 'Hey.yaml'"""
    return clean_recipe_name(name) + ".yaml"


@dataclass
class RecipeItem:
    """Single line in a recipe containing an ingredient and amount"""
    ingredient: Ingredient
    amount: int


class Recipe:
    """Definition of a recipe containing recipe items"""
    def __init__(self):
        self.items: List[RecipeItem] = []
        self.name = "Neues Rezept"
        self.created = datetime.now()
        self.pre_instruction = ""
        self.post_instruction = ""
        # poured by hand after mixing, e.g. Cola (B-050)
        self.top_up: Optional[TopUp] = None
        self.is_fixed = False
        # the file it was loaded from or saved to, None if it has none yet
        self.filename: Optional[str] = None

    def save(self, folder: Optional[str] = None) -> bool:
        """Save the recipe to the drive, as recipe_file_name(name) in the folder
        (default: the user's recipes folder)

        :returns: True if it was saved; False for a fixed recipe, a name without
            usable characters, or a write error (a warning is logged)"""
        # fixed recipes cannot be modified
        if self.is_fixed:
            return False
        if not clean_recipe_name(self.name):
            logging.warning("Recipe name %r has no usable characters, not saved", self.name)
            return False
        if folder is None:
            folder = directories.recipes_directory
        filename = recipe_file_name(self.name)
        filepath = os.path.join(folder, filename)
        data = self.to_yaml()
        result = True
        try:
            with open(filepath, 'w', encoding="utf-8") as file:
                file.write(data)
        except OSError as ex:
            logging.warning("Error in recipe save: %s", ex)
            result = False
        if result:
            self.filename = filename
        return result

    def to_yaml(self):
        """Get the yaml representation of this recipe"""
        data = {}
        data["created"] = self.created
        data["pre_instruction"] = self.pre_instruction
        data["post_instruction"] = self.post_instruction
        if self.top_up is not None:
            data["top_up"] = self.top_up.identifier
        data["items"] = []
        for item in self.items:
            if item.ingredient is None:
                continue
            data_item = {}
            data_item["ingredient"] = item.ingredient.identifier
            data_item["amount"] = item.amount
            data["items"].append(data_item)
        yaml_data = yaml.dump(data, None)
        return yaml_data

    def equal_to(self, recipe):
        """Determine whether this recipe has the given entries

            :param recipe: The recipe to compare this one with
            :result: True if the two recipes are equal, False otherwise
        """
        # check string attributes
        for attribute in ["name", "pre_instruction", "post_instruction"]:
            if getattr(recipe, attribute) != getattr(self, attribute):
                return False
        if recipe.top_up != self.top_up:
            return False
        if len(recipe.items) != len(self.items):
            return False
        for index, self_item in enumerate(self.items):
            if self_item.ingredient != recipe.items[index].ingredient:
                return False
            # ignore the amount for stirring
            if self_item.ingredient.type == IngredientType.STIRR:
                continue
            if self_item.amount != recipe.items[index].amount:
                return False
        return True

    def is_available(self, ports: PortConfiguration, config: BarBotConfig) -> bool:
        """A recipe is available if all its ingredients are available i.e. connected to a port.
        :param config: The barbot config to use for checking if the recipe is available
        """
        for item in self.items:
            if not config.is_ingredient_available(ports, item.ingredient):
                return False
        return True

    @property
    def is_alcoholic(self) -> bool:
        """A recipe is alcoholic if at least one of its ingredients is alcoholic"""
        for item in self.items:
            if item.ingredient.alcoholic():
                return True
        return False

    @property
    def instructions_after_mixing(self) -> List[str]:
        """What the user does after mixing: the top-up first, then the free text"""
        texts = []
        if self.top_up is not None:
            texts.append(self.top_up.instruction)
        if self.post_instruction:
            texts.append(self.post_instruction)
        return texts

    def copy(self):
        """Create a new recipe that has the same content as the current one"""
        recipe = Recipe()
        recipe.name = self.name
        recipe.pre_instruction = self.pre_instruction
        recipe.post_instruction = self.post_instruction
        recipe.top_up = self.top_up
        for item in self.items:
            item_copy = RecipeItem(item.ingredient, item.amount)
            recipe.items.append(item_copy)
        return recipe


class InvalidRecipeError(ValueError):
    """The content of a recipe is not valid"""


def _parse_created(value) -> datetime:
    """Get the creation time, a date without time counts as midnight"""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, str):
        # yaml only converts unquoted four-digit timestamps, so also accept
        # quoted ISO dates and hand-written two-digit years (YY-MM-DD = 20YY-MM-DD)
        text = value.strip()
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            pass
        match = _TWO_DIGIT_YEAR_PATTERN.match(text)
        if match:
            parts = [int(part) if part else 0 for part in match.groups()]
            try:
                return datetime(2000 + parts[0], *parts[1:])
            except ValueError:
                pass
    raise InvalidRecipeError(f"'created' must be a date, got {value!r}")


_TWO_DIGIT_YEAR_PATTERN = re.compile(
    r"^(\d{2})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2})(?::(\d{2}))?)?$"
)
_CREATED_LINE_PATTERN = re.compile(r"^created:.*$", re.MULTILINE)


def _fix_date_format_in_file(filepath: str, yaml_data: str, recipe: "Recipe"):
    """Rewrite a 'created' value that was stored as text with the four-digit
    timestamp, leaving the rest of the file untouched"""
    data = yaml.safe_load(yaml_data)
    if not isinstance(data.get("created"), str):
        return
    fixed = _CREATED_LINE_PATTERN.sub(
        f"created: {recipe.created.isoformat(sep=' ')}", yaml_data, count=1
    )
    if fixed == yaml_data:
        return
    try:
        with open(filepath, 'w', encoding="utf-8") as file:
            file.write(fixed)
        logging.info("Recipe '%s': date '%s' rewritten as %s",
                     recipe.name, data["created"], recipe.created.isoformat(sep=' '))
    except OSError as ex:
        logging.warning("Recipe '%s': could not rewrite the date: %s", recipe.name, ex)


def _parse_instruction(data: dict, key: str) -> str:
    """Get an optional instruction text, missing or empty counts as no instruction"""
    value = data.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise InvalidRecipeError(f"'{key}' must be text, got {value!r}")
    return value


# how top-ups were written before they had their own field (B-050), e.g. "Mit Cola auffüllen"
_TOP_UP_TEXT_PATTERN = re.compile(r"^\s*mit (.+?) auff(?:ü|ue)llen\.?\s*$", re.IGNORECASE)
# names in old texts that mean one of the top-ups
_TOP_UP_ALIASES = {"soda": "sprudelwasser", "tonic": "tonic water"}


def _top_up_from_text(text: str) -> Optional[TopUp]:
    """The top-up an old instruction text like "Mit Cola auffüllen" names, None if it
    is no such text or names no known top-up"""
    match = _TOP_UP_TEXT_PATTERN.match(text)
    if not match:
        return None
    name = match.group(1).strip().lower()
    name = _TOP_UP_ALIASES.get(name, name)
    for top_up in get_all_top_ups():
        if name in (top_up.identifier, top_up.name.lower()):
            return top_up
    return None


def _parse_top_up(data: dict) -> Optional[TopUp]:
    """Get the optional top-up, missing or empty counts as none"""
    value = data.get("top_up")
    if value is None or value == "":
        return None
    top_up = get_top_up(value) if isinstance(value, str) else None
    if top_up is None:
        raise InvalidRecipeError(f"unknown top-up {value!r}")
    return top_up


def _parse_item(item_data) -> RecipeItem:
    """Get a recipe item from its yaml data"""
    if not isinstance(item_data, dict):
        raise InvalidRecipeError(f"item must be a mapping, got {item_data!r}")
    if "ingredient" not in item_data:
        raise InvalidRecipeError(f"item without 'ingredient': {item_data!r}")
    if "amount" not in item_data:
        raise InvalidRecipeError(f"item without 'amount': {item_data!r}")
    ingredient = get_ingredient_by_identifier(item_data["ingredient"])
    if ingredient is None:
        raise InvalidRecipeError(f"unknown ingredient {item_data['ingredient']!r}")
    amount = item_data["amount"]
    # bool is a subclass of int, but 'amount: yes' is not an amount
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount <= 0:
        raise InvalidRecipeError(f"amount must be a positive number, got {amount!r}")
    return RecipeItem(ingredient, amount)


def _parse_recipe(data, name: str) -> Recipe:
    """Create a recipe from parsed yaml data, raise InvalidRecipeError if it is not valid"""
    if not isinstance(data, dict):
        raise InvalidRecipeError(f"expected a mapping at the top level, got {type(data).__name__}")
    if "created" not in data:
        raise InvalidRecipeError("missing 'created'")
    if "items" not in data:
        raise InvalidRecipeError("missing 'items'")
    if not isinstance(data["items"], list):
        raise InvalidRecipeError("'items' must be a list")
    r = Recipe()
    r.name = name
    r.created = _parse_created(data["created"])
    r.pre_instruction = _parse_instruction(data, "pre_instruction")
    r.post_instruction = _parse_instruction(data, "post_instruction")
    r.top_up = _parse_top_up(data)
    if r.top_up is None:
        # recipes from before B-050 name the top-up in the text: it becomes the field, and
        # the recipe file gets it the next time the recipe is saved
        r.top_up = _top_up_from_text(r.post_instruction)
        if r.top_up is not None:
            r.post_instruction = ""
    r.items = [_parse_item(item_data) for item_data in data["items"]]
    return r


def load_recipe_from_yaml(yaml_string: str, name: str) -> Optional[Recipe]:
    """Load a recipe from its yaml representation. The name is not part of the yaml,
    so it has to be provided separately.

    :returns: The recipe, or None if the yaml is not a valid recipe (a warning is logged)"""
    try:
        return _parse_recipe(yaml.safe_load(yaml_string), name)
    except (yaml.YAMLError, InvalidRecipeError) as ex:
        logging.warning("Recipe '%s' skipped, it is not valid: %s", name, ex)
        return None


def load_recipe_from_file(folder: str, filename: str, fix_date_format: bool = False) -> Optional[Recipe]:
    """Load a recipe from a file

        :param folder: Parent folder of the file
        :param filename: Name of the file to load, should be "*.yaml"
        :param fix_date_format: Rewrite a 'created' date stored as text (e.g. a two-digit
            year) in the file as a four-digit timestamp
        :returns: The recipe, or None if the file can't be read or is not valid (a warning is logged)
    """
    yaml_data = None
    try:
        filepath = os.path.join(folder, filename)
        with open(filepath, 'r', encoding="utf-8") as file:
            yaml_data = file.read()
    except (OSError, UnicodeDecodeError) as ex:
        logging.warning("Recipe file '%s' skipped, it can't be read: %s", filename, ex)
        return None

    # do not include '.yaml'
    name = os.path.splitext(filename)[0]

    recipe = load_recipe_from_yaml(yaml_data, name)
    if recipe is not None:
        recipe.filename = filename
    if recipe is not None and fix_date_format:
        _fix_date_format_in_file(filepath, yaml_data, recipe)
    return recipe
