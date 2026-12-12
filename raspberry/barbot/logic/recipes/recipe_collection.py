"""Recipe collection management"""

__all__ = ["RecipeCollection"]

import logging
import os
import shutil
import tempfile
from typing import List, Optional

from ..config import recipes_directory, old_recipes_directory
from ..config import BarBotConfig, PortConfiguration
from .recipe_set import SET_FILE_NAME
from .recipe import (
    Recipe, RecipeFilter, clean_recipe_name, load_recipe_from_file, recipe_file_name,
)


class RecipeCollection:
    """Collection holding the user's own recipes and the recipes of the active set"""
    def __init__(self, set_directory: Optional[str] = None):
        """:param set_directory: The folder of the active recipe set, None for no set"""
        self._recipes: List[Recipe] = []
        # every recipe of the active set, also those hidden by a user recipe of the same name
        self._set_recipes: List[Recipe] = []
        self.set_directory = set_directory
        self.filter = RecipeFilter(descending=True)

    def load(self):
        """Load the user's recipes and the recipes of the active set. The set's
        recipes are read-only (is_fixed), and a user recipe hides a set recipe
        that uses the same file name, e.g. one saved from it to change it."""
        self._recipes.clear()
        # user recipes
        for file in os.listdir(recipes_directory):
            if not file.endswith(".yaml"):
                continue
            r = load_recipe_from_file(recipes_directory, file, fix_date_format=True)
            if r is not None:
                r.is_fixed = False
                self._recipes.append(r)
        # recipes of the active set
        self._set_recipes = []
        if self.set_directory is not None and os.path.isdir(self.set_directory):
            for file in sorted(os.listdir(self.set_directory)):
                if not file.endswith(".yaml") or file == SET_FILE_NAME:
                    continue
                r = load_recipe_from_file(self.set_directory, file)
                if r is not None:
                    r.is_fixed = True
                    self._set_recipes.append(r)
        taken = {recipe_file_name(r.name) for r in self._recipes}
        self._recipes.extend(r for r in self._set_recipes if recipe_file_name(r.name) not in taken)

    def _show_hidden_set_recipe(self, filename: str):
        """Show the set recipe of this file name again once no user recipe hides it"""
        if any(recipe_file_name(r.name) == filename for r in self._recipes):
            return
        for recipe in self._set_recipes:
            if recipe_file_name(recipe.name) == filename:
                self._recipes.append(recipe)

    def get_filtered(self, ports: PortConfiguration, config: BarBotConfig, recipe_filter: RecipeFilter = None) -> List[Recipe]:
        """Get a filtered list of recipes using the given filter"""
        if recipe_filter is None:
            recipe_filter = self.filter
        # lazy loading
        if self._recipes is None:
            self.load()
        filtered = []
        for recipe in self._recipes:
            if recipe_filter is not None:
                is_alcoholic = recipe.is_alcoholic
                if is_alcoholic and not recipe_filter.show_alcoholic:
                    continue
                if not is_alcoholic and not recipe_filter.show_non_acloholic:
                    continue
                if recipe_filter.only_available and not recipe.is_available(ports, config):
                    continue
            filtered.append(recipe)
        desc = recipe_filter.descending if recipe_filter is not None else False
        filtered.sort(key=lambda r: r.created, reverse=desc)
        return filtered

    def name_is_taken(self, name: str, ignore: Optional[Recipe] = None) -> bool:
        """Whether another recipe (user or set) already has a name that maps to
        the same file as this one, e.g. 'Hey!' and 'Hey?' both use 'Hey.yaml'.
        :param name: The name to check
        :param ignore: A recipe that doesn't count, e.g. the one being edited"""
        filename = recipe_file_name(name)
        return any(
            recipe_file_name(recipe.name) == filename
            for recipe in self._recipes
            if recipe is not ignore
        )

    def remove(self, recipe: Recipe):
        """Remove a recipe from the collection.
        The removed recipe will not be displayed anymore
        but the file will be backed up in the old_recipes folder.
        Set recipes can't be removed.
        :param recipe: The recipe to remove"""
        if recipe.is_fixed:
            logging.warning("Set recipe '%s' can't be removed", recipe.name)
            return
        filename = recipe.filename or recipe_file_name(recipe.name)
        old_name = os.path.join(recipes_directory, filename)
        if os.path.isfile(old_name):
            os.rename(old_name, _archive_path(filename))
        if recipe in self._recipes:
            self._recipes.remove(recipe)
        self._show_hidden_set_recipe(filename)

    def replace(self, original: Recipe, edited: Recipe) -> bool:
        """Save an edited recipe in place of the original (which may have
        another name). The edited one is saved first; only when that worked is
        the original moved to old_recipes, so a failed save loses nothing.
        :returns: False if the name is empty or taken by another recipe, or
            saving failed; the original is untouched then"""
        name = clean_recipe_name(edited.name)
        if not name:
            logging.warning("Recipe name %r has no usable characters", edited.name)
            return False
        filename = recipe_file_name(name)
        others = [r for r in self._recipes if r is not original and r is not edited]
        original_file = original.filename or recipe_file_name(original.name)
        if any(recipe_file_name(r.name) == filename for r in others) or (
                filename != original_file
                and os.path.exists(os.path.join(recipes_directory, filename))):
            logging.warning("Recipe name '%s' is taken, not saved", name)
            return False
        edited.name = name
        # Save into a folder of its own next to the recipes, archive a copy of
        # the original, then swap the new file in. The original's file goes
        # only after that worked, so no step can lose both versions.
        original_path = os.path.join(recipes_directory, original_file)
        has_original_file = os.path.isfile(original_path)
        archive = None
        staging = tempfile.mkdtemp(prefix=".saving-", dir=recipes_directory)
        try:
            if not edited.save(staging):
                return False
            if has_original_file:
                archive = _archive_path(original_file)
                shutil.copy2(original_path, archive)
            os.replace(os.path.join(staging, filename), os.path.join(recipes_directory, filename))
            if has_original_file and original_file != filename:
                os.remove(original_path)
        except OSError as ex:
            logging.warning("Recipe '%s' not saved: %s", name, ex)
            if archive is not None and os.path.isfile(archive):
                os.remove(archive)
            return False
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        if original in self._recipes:
            self._recipes.remove(original)
        edited.filename = filename
        self._recipes.append(edited)
        self._show_hidden_set_recipe(original_file)
        return True

    def add(self, recipe: Recipe) -> bool:
        """Add a new recipe to the list and save it. Its name is cleaned first
        (see clean_recipe_name), so it shows the name its file has.
        :param recipe: The recipe to add
        :returns: False if the name is empty or taken, or saving failed"""
        name = clean_recipe_name(recipe.name)
        if not name:
            logging.warning("Recipe name %r has no usable characters", recipe.name)
            return False
        if self.name_is_taken(name) \
                or os.path.exists(os.path.join(recipes_directory, recipe_file_name(name))):
            logging.warning("Recipe name '%s' is taken, not saved", name)
            return False
        recipe.name = name
        if not recipe.save(recipes_directory):
            return False
        self._recipes.append(recipe)
        return True


def _archive_path(filename: str) -> str:
    """A free path in old_recipes for an old version of this recipe file:
    <name>_001.yaml, <name>_002.yaml, ..."""
    stem = os.path.splitext(filename)[0]
    index = 0
    while True:
        index += 1
        path = os.path.join(old_recipes_directory, f"{stem}_{index:03d}.yaml")
        if not os.path.isfile(path):
            return path
