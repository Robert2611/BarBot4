"""Which LED modes the strip and the platform ring show in each situation (B-055).

The admin chooses them on the "Beleuchtung" page; they are kept by name in
BarBotConfig. A name the protocol doesn't know, or a mode the connected
mainboard firmware doesn't show, falls back to the setting's default, which
is what the machine always did.
"""
from enum import Enum
from typing import Dict, List, Optional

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


# situation -> config field. The strip has no setting of its own while the
# machine waits for a glass: it keeps showing what it showed before.
STRIP_SETTING: Dict[LightSituation, str] = {
    LightSituation.IDLE: "led_idle",
    LightSituation.MIXING: "led_mixing",
    LightSituation.DONE: "led_done",
}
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
