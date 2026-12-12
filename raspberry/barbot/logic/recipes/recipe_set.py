"""Recipe sets: shipped recipe collections made for one set of pump ingredients (B-049)"""

__all__ = [
    "RecipeSet", "PortSwap", "RECIPE_SETS_DIRECTORY", "DEFAULT_RECIPE_SET", "SET_FILE_NAME",
    "load_recipe_set", "get_recipe_sets", "get_recipe_set", "plan_ports", "port_swaps", "active_recipe_set",
]

from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
from typing import Dict, List, Optional

import yaml

from ..config.ingredients import Ingredient, get_ingredient_by_identifier
from ..config.port_config import PORT_COUNT, PortConfiguration

# shipped next to the barbot package, in the repository and in the wheel
RECIPE_SETS_DIRECTORY = Path(__file__).resolve().parents[3] / "recipe-collections"
# the set a machine uses until the admin chooses another one
DEFAULT_RECIPE_SET = "standard-set"
# the file in a set's folder that describes the set
SET_FILE_NAME = "set.yaml"


@dataclass
class RecipeSet:
    """A folder of read-only recipes that need only the set's pump ingredients"""
    identifier: str
    name: str
    description: str
    # what has to be on hand besides the pumps, e.g. "Cola, Sprite"
    by_hand: str
    pumps: List[Ingredient] = field(default_factory=list)
    directory: str = ""


@dataclass
class PortSwap:
    """A port whose bottle changes when switching to another set"""
    port: int
    old: Optional[Ingredient]
    new: Optional[Ingredient]


def _text(data: dict, key: str) -> str:
    """An optional text of the set file, missing counts as empty"""
    value = data.get(key)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"'{key}' must be text, got {value!r}")
    return value


def _pumps(data: dict) -> List[Ingredient]:
    """The pump ingredients of the set file: at most PORT_COUNT known ones, no duplicates"""
    identifiers = data.get("pumps")
    if not isinstance(identifiers, list) or not identifiers:
        raise ValueError("'pumps' must be a list of ingredients")
    if len(identifiers) > PORT_COUNT:
        raise ValueError(f"{len(identifiers)} pumps, the machine has {PORT_COUNT}")
    if len(set(map(str, identifiers))) != len(identifiers):
        raise ValueError("an ingredient is listed twice in 'pumps'")
    pumps = []
    for identifier in identifiers:
        ingredient = get_ingredient_by_identifier(identifier) if isinstance(identifier, str) else None
        if ingredient is None:
            raise ValueError(f"unknown ingredient {identifier!r} in 'pumps'")
        pumps.append(ingredient)
    return pumps


def load_recipe_set(directory: str) -> Optional[RecipeSet]:
    """Load the set described by the set file in this folder.
    :returns: The set, or None if the folder has no valid set file (a warning is logged)"""
    identifier = os.path.basename(os.path.normpath(directory))
    try:
        with open(os.path.join(directory, SET_FILE_NAME), "r", encoding="utf-8") as file:
            data = yaml.safe_load(file)
        if not isinstance(data, dict):
            raise ValueError("expected a mapping at the top level")
        return RecipeSet(
            identifier=identifier,
            name=_text(data, "name") or identifier,
            description=_text(data, "description"),
            by_hand=_text(data, "by_hand"),
            pumps=_pumps(data),
            directory=str(directory),
        )
    except (OSError, UnicodeDecodeError, yaml.YAMLError, ValueError) as ex:
        logging.warning("Recipe set '%s' skipped, it is not valid: %s", identifier, ex)
        return None


def get_recipe_sets(root: Optional[Path] = None) -> List[RecipeSet]:
    """All valid sets, the default set first, the others by name.
    :param root: The folder holding the set folders (default: the shipped sets)"""
    root = Path(root) if root is not None else RECIPE_SETS_DIRECTORY
    if not root.is_dir():
        return []
    sets = [load_recipe_set(str(folder)) for folder in sorted(root.iterdir()) if folder.is_dir()]
    return sorted((s for s in sets if s is not None),
                  key=lambda s: (s.identifier != DEFAULT_RECIPE_SET, s.name))


def get_recipe_set(identifier: str, root: Optional[Path] = None) -> Optional[RecipeSet]:
    """The set with this identifier (its folder name), None if there is no valid one"""
    return next((s for s in get_recipe_sets(root) if s.identifier == identifier), None)


def active_recipe_set(identifier: str, root: Optional[Path] = None) -> Optional[RecipeSet]:
    """The set a machine configured with this identifier uses: that set, or the
    default set if it doesn't exist (any more), None if neither does"""
    sets = get_recipe_sets(root)
    chosen = next((s for s in sets if s.identifier == identifier), None)
    if chosen is None:
        logging.warning("Recipe set '%s' not found, using '%s'", identifier, DEFAULT_RECIPE_SET)
        chosen = next((s for s in sets if s.identifier == DEFAULT_RECIPE_SET), None)
    return chosen


def plan_ports(ports: PortConfiguration, recipe_set: RecipeSet) -> Dict[int, Optional[Ingredient]]:
    """The ports for this set, changing as few bottles as possible: an ingredient
    of the set that is already connected stays on its port, the others go on the
    ports whose ingredient the set doesn't use, lowest first. Ports left over are
    emptied.
    :returns: port -> ingredient for every port"""
    plan: Dict[int, Optional[Ingredient]] = {}
    for port in range(PORT_COUNT):
        ingredient = ports.ingredient_at_port(port)
        plan[port] = ingredient if ingredient in recipe_set.pumps else None
    missing = [i for i in recipe_set.pumps if i not in plan.values()]
    free = [port for port, ingredient in plan.items() if ingredient is None]
    for port, ingredient in zip(free, missing):
        plan[port] = ingredient
    return plan


def port_swaps(ports: PortConfiguration, plan: Dict[int, Optional[Ingredient]]) -> List[PortSwap]:
    """The ports whose ingredient the plan changes, in port order"""
    return [
        PortSwap(port, ports.ingredient_at_port(port), new)
        for port, new in sorted(plan.items())
        if ports.ingredient_at_port(port) != new
    ]

