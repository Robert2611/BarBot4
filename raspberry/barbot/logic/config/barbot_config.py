"""Barbot main configuration"""

__all__ = [
    "BarBotConfig", "PUMP_POWER_MIN", "PUMP_POWER_MAX", "CLEANING_TIME_MIN", "CLEANING_TIME_MAX",
    "STIRRING_TIME_MIN", "stirring_seconds", "STRIP_LIGHT_SETTINGS", "PLATFORM_LIGHT_SETTINGS",
]

from io import TextIOWrapper
import logging
import os
from typing import List

import yaml

from ...backlight import limit_brightness
from ..communication.protocol_spec import COMMANDS, Command, LEDMode, PlatformLEDMode
from .directories import data_directory
from .ingredients import Ingredient, IngredientType, get_all_ingredients
from .port_config import PortConfiguration

# Pump power is a percentage. The mainboard's SetPumpPower only accepts this
# range and answers NAK otherwise (protocol/protocol.yaml).
_PUMP_POWER = COMMANDS[Command.SET_PUMP_POWER].parameters[0]
PUMP_POWER_MIN: int = _PUMP_POWER.minimum
PUMP_POWER_MAX: int = _PUMP_POWER.maximum

# Cleaning time in ms, sent as Clean's duration as it is.
_CLEAN_DURATION = COMMANDS[Command.CLEAN].parameters[1]
CLEANING_TIME_MIN: int = _CLEAN_DURATION.minimum
CLEANING_TIME_MAX: int = _CLEAN_DURATION.maximum

# Stirring time is stored in ms but Mix takes whole seconds and has no maximum
# (B-036): anything below its minimum would be sent as 'Mix 0' and refused.
_MIX_SECONDS_MIN: int = COMMANDS[Command.MIX].parameters[0].minimum
STIRRING_TIME_MIN: int = _MIX_SECONDS_MIN * 1000

# setting -> (minimum, maximum or None), the ranges the mainboard accepts
_FIRMWARE_RANGES = {
    "pump_power": (PUMP_POWER_MIN, PUMP_POWER_MAX),
    "pump_power_sirup": (PUMP_POWER_MIN, PUMP_POWER_MAX),
    "cleaning_time": (CLEANING_TIME_MIN, CLEANING_TIME_MAX),
    "stirring_time": (STIRRING_TIME_MIN, None),
}


# the LED settings (B-055): the name of a mode, LEDMode for the strip and
# PlatformLEDMode for the platform ring, per situation
STRIP_LIGHT_SETTINGS = ["led_idle", "led_mixing", "led_done", "led_crushing", "led_stirring", "led_sugar",
                        "led_error"]
PLATFORM_LIGHT_SETTINGS = ["platform_led_idle", "platform_led_place_glass", "platform_led_mixing",
                           "platform_led_done"]


def stirring_seconds(stirring_time_ms: float) -> int:
    """The whole seconds Mix is sent for a stirring time in ms: rounded half
    up, and never below what Mix accepts"""
    return max(_MIX_SECONDS_MIN, int(stirring_time_ms / 1000 + 0.5))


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
    # the recipe set in use, the name of its folder in recipe-collections (B-049)
    recipe_set: str = "standard-set"
    # LED modes per situation (B-055), by name; the defaults are what the
    # machine always did
    led_idle: str = LEDMode.RAINBOW.name
    # the defaults of B-056 need firmware v4.7.0, see lighting.OLD_FIRMWARE_DEFAULT
    led_mixing: str = LEDMode.COLOR_DRAFT.name
    led_done: str = LEDMode.POSITION_WATERFALL.name
    led_crushing: str = LEDMode.COLOR_PULSE.name
    led_stirring: str = LEDMode.COLOR_PULSE.name
    led_sugar: str = LEDMode.COLOR_PULSE.name
    led_error: str = LEDMode.ERROR_PULSE.name
    platform_led_idle: str = PlatformLEDMode.OFF.name
    platform_led_place_glass: str = PlatformLEDMode.BLINK.name
    platform_led_mixing: str = PlatformLEDMode.CHASE.name
    platform_led_done: str = PlatformLEDMode.BLINK.name
    # the display's backlight in percent (B-057); 40 % is about 100 of the touchscreen's 255
    screen_brightness: int = 40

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
        self._limit_to_firmware_ranges()
        self._check_light_modes()
        self._limit_brightness()
        return True

    def _check_light_modes(self):
        """Replace an LED mode name the protocol doesn't know with the default"""
        for fields, modes in ((STRIP_LIGHT_SETTINGS, LEDMode), (PLATFORM_LIGHT_SETTINGS, PlatformLEDMode)):
            for field in fields:
                value = getattr(self, field)
                if value not in modes.__members__:
                    default = getattr(BarBotConfig, field)
                    logging.warning("Config '%s' is %r, not an LED mode, using %r", field, value, default)
                    setattr(self, field, default)

    def _limit_brightness(self):
        """Keep the backlight bright enough to see the slider (B-057)"""
        limited = limit_brightness(self.screen_brightness)
        if limited != self.screen_brightness:
            logging.warning("Config 'screen_brightness' is %r, using %i", self.screen_brightness, limited)
            self.screen_brightness = limited

    def _limit_to_firmware_ranges(self):
        """Keep settings that are sent to the mainboard within what it accepts.
        Values outside were always rejected by the mainboard, so limiting them
        can't change a setup that works."""
        for field, (minimum, maximum) in _FIRMWARE_RANGES.items():
            value = getattr(self, field)
            default = getattr(BarBotConfig, field)
            # bool is a subclass of int, but 'true' is not a number
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                logging.warning("Config '%s' is %r, not a number, using %i", field, value, default)
                setattr(self, field, default)
                continue
            limited = max(int(value), minimum)
            if maximum is not None:
                limited = min(limited, maximum)
            if limited != value:
                logging.warning("Config '%s' is %r, outside %i..%s, using %i",
                                field, value, minimum, maximum or "", limited)
                setattr(self, field, limited)
