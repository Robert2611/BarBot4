"""Barbot main configuration"""

__all__ = ["BarBotConfig", "PUMP_POWER_MIN", "PUMP_POWER_MAX"]

from io import TextIOWrapper
import logging
import os
from typing import List

import yaml

from ..communication.protocol_spec import COMMANDS, Command
from .directories import data_directory
from .ingredients import Ingredient, IngredientType, get_all_ingredients
from .port_config import PortConfiguration

# Pump power is a percentage. The mainboard's SetPumpPower only accepts this
# range and answers NAK otherwise (protocol/protocol.yaml).
_PUMP_POWER = COMMANDS[Command.SET_PUMP_POWER].parameters[0]
PUMP_POWER_MIN: int = _PUMP_POWER.minimum
PUMP_POWER_MAX: int = _PUMP_POWER.maximum
_PUMP_POWER_FIELDS = ("pump_power", "pump_power_sirup")


def _same_kind(value, default) -> bool:
    """Whether a loaded value can replace the default: text for text, true/false
    for flags, and any number (not a flag) for numbers"""
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, type(default))


# pylint: disable=locally-disabled, too-many-instance-attributes
class BarBotConfig:
    """Configuration for the barbot"""
    # fields
    mac_address: str = ""
    max_speed: int = 200
    max_accel: int = 300
    max_cocktail_size: int = 30
    admin_password: str = "0000"
    pump_power: int = 100
    pump_power_sirup: int = 100
    balance_offset: int = -119.1
    balance_calibration: int = -1040
    cleaning_time: int = 3000
    stirrer_connected: bool = True
    stirring_time: int = 3000
    ice_crusher_connected: bool = False
    ice_amount: int = 100
    straw_dispenser_connected: bool = False
    sugar_dispenser_connected: bool = False
    sugar_per_unit: int = 4

    def __init__(self, load_on_init: bool = True):
        self._filename = os.path.join(data_directory, "config.yaml")
        cls_annotations = BarBotConfig.__dict__.get('__annotations__', {})
        self._fields = [field for field, type in cls_annotations.items()]
        if load_on_init is True and not self.load():
            logging.warning("Config not found, write default.")
            self.save()

    def is_ingredient_available(self, ports: PortConfiguration, ingredient_: Ingredient):
        """Check if an ingredient is available at the barbot.
        :param ingredient_: The ingredient to check"""
        if ingredient_.type == IngredientType.STIRR:
            return self.stirrer_connected
        if ingredient_.type == IngredientType.SUGAR:
            return self.sugar_dispenser_connected
        return ingredient_ in ports.connected_ingredients

    def get_ingredient_list(
        self,
        ports: PortConfiguration,
        only_available=False,
        only_normal=False,
        only_weighed=False
    ) -> List[Ingredient]:
        """Get list of ingredients
        :param only_available: If set to true,
        only return ingredients that are currently connected to ports
        :param only_normal: If set to true, only return ingredients that are pumped
        :param only_weighed: If set to true, only return ingredients that are added by weight
        """
        filtered = []
        for ingredient in get_all_ingredients():
            if only_available and not self.is_ingredient_available(ports, ingredient):
                continue
            if IngredientType.STIRR == ingredient.type:
                if only_normal is True:
                    continue
                if only_weighed is True:
                    continue
            if IngredientType.SUGAR == ingredient.type:
                if only_normal is True:
                    continue
            filtered.append(ingredient)
        return filtered

    def save(self, output_stream: TextIOWrapper = None):
        """Save the current config values to the hard drive"""
        # prepare data
        data = {field: getattr(self, field) for field in self._fields}
        yaml_data = yaml.dump(data, None, default_flow_style=False)
        # write text
        result = True
        try:
            if output_stream is not None:
                output_stream.write(yaml_data)
            else:
                with open(self._filename, 'w', encoding="utf-8") as file:
                    file.write(yaml_data)
        except OSError:
            result = False
        return result

    @property
    def is_mac_address_valid(self):
        """Get whether the mac address has the correct structure"""
        if self.mac_address is None:
            return False
        return len(self.mac_address.strip()) == 17

    def load(self, input_stream: TextIOWrapper = None) -> bool:
        """Load the config from file.

        A broken file never raises: unreadable files, broken YAML and values
        of the wrong kind are logged as warnings and keep their defaults.
        :returns: False only if there is no file to read"""
        try:
            if input_stream is not None:
                text = input_stream.read()
            else:
                with open(self._filename, 'r', encoding="utf-8-sig") as configfile:
                    text = configfile.read()
        except UnicodeDecodeError as ex:
            logging.warning("Config can't be read, using defaults: %s", ex)
            text = ""
        except OSError:
            return False
        try:
            data = yaml.safe_load(text.lstrip("\ufeff"))
        except yaml.YAMLError as ex:
            logging.warning("Config is not valid YAML, using defaults: %s", ex)
            data = None
        if data is None:
            data = {}
        if not isinstance(data, dict):
            logging.warning("Config is not a mapping, using defaults: %r", data)
            data = {}
        for field in self._fields:
            if field not in data:
                continue
            value = data[field]
            default = getattr(BarBotConfig, field)
            if _same_kind(value, default):
                setattr(self, field, value)
            else:
                logging.warning("Config '%s' is %r, using %r", field, value, default)
        self._limit_pump_power()
        return True

    def _limit_pump_power(self):
        """Keep the pump power within what the mainboard accepts. Values outside
        were always rejected by the mainboard, so limiting them can't change a
        setup that works."""
        for field in _PUMP_POWER_FIELDS:
            value = getattr(self, field)
            default = getattr(BarBotConfig, field)
            # bool is a subclass of int, but 'true' is not a power
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                logging.warning("Config '%s' is %r, not a number, using %i", field, value, default)
                setattr(self, field, default)
                continue
            limited = min(max(int(value), PUMP_POWER_MIN), PUMP_POWER_MAX)
            if limited != value:
                logging.warning("Config '%s' is %r, outside %i..%i %%, using %i",
                                field, value, PUMP_POWER_MIN, PUMP_POWER_MAX, limited)
                setattr(self, field, limited)
