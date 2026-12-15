"""Which LED modes the strip and the platform ring show in each situation (B-055).

The admin chooses them on the "Licht & Bildschirm" page; they are kept by name in
BarBotConfig. A name the protocol doesn't know, or a mode the connected
mainboard firmware doesn't show, falls back to the setting's default, which
is what the machine always did.
"""
from enum import Enum
from typing import Dict, List, Optional, Tuple

from ..communication import Command, LEDMode, Mainboard, PlatformLEDMode
from ..config.barbot_config import BarBotConfig


# how long the admin page shows a chosen mode before the idle lights return
LIGHT_PREVIEW_SEC = 6


class LightSituation(Enum):
    """The situations the LEDs can be chosen for"""
    IDLE = "idle"
    PLACE_GLASS = "place_glass"
    MIXING = "mixing"
    DONE = "done"
    # the steps at the extension boards and errors while mixing (B-056)
    CRUSHING = "crushing"
    STIRRING = "stirring"
    SUGAR = "sugar"
    ERROR = "error"


# situation -> config field. The strip has no setting of its own while the
# machine waits for a glass: it keeps showing what it showed before.
STRIP_SETTING: Dict[LightSituation, str] = {
    LightSituation.IDLE: "led_idle",
    LightSituation.MIXING: "led_mixing",
    LightSituation.DONE: "led_done",
    LightSituation.CRUSHING: "led_crushing",
    LightSituation.STIRRING: "led_stirring",
    LightSituation.SUGAR: "led_sugar",
    LightSituation.ERROR: "led_error",
}
# The default of these settings is a mode older firmware doesn't show. There
# the strip shows this instead, what it showed before B-056.
OLD_FIRMWARE_DEFAULT: Dict[str, LEDMode] = {
    "led_mixing": LEDMode.DRAFT_POSITION,
    "led_crushing": LEDMode.DRAFT_POSITION,
    "led_stirring": LEDMode.DRAFT_POSITION,
    "led_sugar": LEDMode.DRAFT_POSITION,
    "led_error": LEDMode.DRAFT_POSITION,
}

# Colour of the colour modes (COLOR_DRAFT, PROGRESS, COLOR_PULSE) at the
# crusher, as red, green, blue. Pouring, stirring and sugar use the colour
# of their ingredient.
CRUSHING_COLOR = (120, 200, 255)
# what the colour modes show in the admin page's preview
PREVIEW_COLOR = (255, 140, 0)
PREVIEW_PROGRESS = 60

RGB = Tuple[int, int, int]
PLATFORM_SETTING: Dict[LightSituation, str] = {
    LightSituation.IDLE: "platform_led_idle",
    LightSituation.PLACE_GLASS: "platform_led_place_glass",
    LightSituation.MIXING: "platform_led_mixing",
    LightSituation.DONE: "platform_led_done",
}


def supported_strip_modes(mainboard: Mainboard) -> List[LEDMode]:
    """The strip modes the connected mainboard shows"""
    return [mode for mode in LEDMode if mainboard.supports_led_mode(mode)]


def supported_platform_modes(mainboard: Mainboard) -> List[PlatformLEDMode]:
    """The platform modes the connected mainboard takes"""
    return [mode for mode in PlatformLEDMode if mainboard.supports_platform_led_mode(mode)]


def strip_mode(config: BarBotConfig, mainboard: Mainboard, situation: LightSituation) -> Optional[LEDMode]:
    """The strip mode for a situation, None if the strip keeps what it shows"""
    field = STRIP_SETTING.get(situation)
    if field is None:
        return None
    mode = LEDMode.__members__.get(getattr(config, field))
    if mode is None or not mainboard.supports_led_mode(mode):
        mode = LEDMode[getattr(BarBotConfig, field)]
    if not mainboard.supports_led_mode(mode):
        mode = OLD_FIRMWARE_DEFAULT[field]
    return mode


def platform_mode(config: BarBotConfig, mainboard: Mainboard,
                  situation: LightSituation) -> Optional[PlatformLEDMode]:
    """The platform mode for a situation, None if the ring keeps what it shows"""
    field = PLATFORM_SETTING.get(situation)
    if field is None:
        return None
    mode = PlatformLEDMode.__members__.get(getattr(config, field))
    if mode is None or not mainboard.supports_platform_led_mode(mode):
        mode = PlatformLEDMode[getattr(BarBotConfig, field)]
    return mode


def show_lights(config: BarBotConfig, mainboard: Mainboard, situation: LightSituation):
    """Send the modes chosen for a situation: the platform first, then the strip"""
    platform = platform_mode(config, mainboard, situation)
    if platform is not None:
        mainboard.set(Command.PLATFORM_LED, platform.value)
    strip = strip_mode(config, mainboard, situation)
    if strip is not None:
        mainboard.set(Command.SET_LED, strip.value)


def strip_color(argb: int) -> RGB:
    """The strip colour of an ingredient's colour (0xAARRGGBB): as bright as
    the strip can show it, so dark ingredients (cola) still light up. Black is
    shown white."""
    red, green, blue = (argb >> 16) & 0xFF, (argb >> 8) & 0xFF, argb & 0xFF
    brightest = max(red, green, blue)
    if brightest == 0:
        return (255, 255, 255)
    return tuple(round(part * 255 / brightest) for part in (red, green, blue))


def show_step_lights(config: BarBotConfig, mainboard: Mainboard, situation: LightSituation,
                     color: Optional[RGB] = None, progress: Optional[int] = None):
    """Show the strip mode of a step while mixing (B-056): first the colour
    and the progress, which only firmware that knows them gets, then the mode.
    The platform ring keeps what it shows."""
    if color is not None and mainboard.supports_set_led_color_command:
        mainboard.set(Command.SET_LED_COLOR, *color)
    if progress is not None and mainboard.supports_set_led_progress_command:
        mainboard.set(Command.SET_LED_PROGRESS, max(0, min(100, progress)))
    mode = strip_mode(config, mainboard, situation)
    if mode is not None:
        mainboard.set(Command.SET_LED, mode.value)
