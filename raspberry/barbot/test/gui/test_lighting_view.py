"""Admin → Beleuchtung (B-055): a selector per situation for the strip and the
platform; choosing a mode shows it, saving keeps it in the config."""
import pytest
import yaml

from barbot.gui.view.admin import Lighting
from barbot.gui.view.admin.lighting import (
    PLATFORM_MODE_NAMES, PLATFORM_ROWS, STRIP_MODE_NAMES, STRIP_ROWS,
)
from barbot.logic.communication import LEDMode, PlatformLEDMode
from barbot.logic.config.barbot_config import PLATFORM_LIGHT_SETTINGS, STRIP_LIGHT_SETTINGS

from .machine import Machine, use_temporary_data
from .test_flows import login


@pytest.fixture(name="folders")
def fixture_folders(monkeypatch, tmp_path):
    return use_temporary_data(monkeypatch, tmp_path)


def make_machine(qtbot, version=None):
    machine = Machine(qtbot)
    if version is not None:
        machine.fake.set_result_for_getter("GetFirmwareVersion", version)
    machine.start()
    return machine


@pytest.fixture(name="machine")
def fixture_machine(qtbot, folders):  # pylint: disable=unused-argument
    machine = make_machine(qtbot)
    yield machine
    machine.stop()


def open_lighting(machine) -> Lighting:
    login(machine)
    machine.tap("Licht && Bildschirm")
    assert isinstance(machine.view, Lighting)
    return machine.view


def items(view, field):
    return [text for text, _ in view.selector(field).get_items()]


def test_every_mode_and_setting_has_a_name():
    assert set(STRIP_MODE_NAMES) == set(LEDMode)
    assert set(PLATFORM_MODE_NAMES) == set(PlatformLEDMode)
    assert [field for _, field in STRIP_ROWS] == STRIP_LIGHT_SETTINGS
    assert [field for _, field in PLATFORM_ROWS] == PLATFORM_LIGHT_SETTINGS


def test_the_selectors_show_the_current_modes(machine):
    machine.config.led_idle = "TWINKLE"
    view = open_lighting(machine)
    assert view.selector("led_idle").text() == "Funkeln"
    assert view.selector("platform_led_place_glass").text() == "Blinken"
    assert items(view, "led_mixing") == list(STRIP_MODE_NAMES.values())
    assert items(view, "platform_led_done") == list(PLATFORM_MODE_NAMES.values())


def test_choosing_a_mode_shows_it(machine):
    view = open_lighting(machine)
    machine.choose(view.selector("led_mixing"), "Atmen")
    machine.wait_until(lambda: f"SetLED {LEDMode.BREATHING.value}" in machine.sent("SetLED"))
    machine.choose(view.selector("platform_led_idle"), "Pulsieren")
    machine.wait_until(lambda: f"PlatformLED {PlatformLEDMode.PULSING.value}" in machine.sent("PlatformLED"))
    # nothing is kept before saving
    assert machine.config.led_mixing == "DRAFT_POSITION"


def test_saving_keeps_the_modes_and_shows_the_idle_ones(machine, folders):
    view = open_lighting(machine)
    machine.choose(view.selector("led_idle"), "Regenbogen langsam")
    machine.choose(view.selector("platform_led_done"), "Kreisen")
    # the previews go out from the bot thread: let them arrive before clearing
    machine.wait_until(lambda: f"PlatformLED {PlatformLEDMode.CHASE.value}" in machine.sent("PlatformLED"))
    machine.fake.sent_lines.clear()
    machine.tap("Speichern")
    machine.wait_splash("Beleuchtung wurde gespeichert")
    assert (machine.config.led_idle, machine.config.platform_led_done) == ("RAINBOW_SLOW", "CHASE")
    saved = yaml.safe_load((folders["data"] / "config.yaml").read_text(encoding="utf-8"))
    assert (saved["led_idle"], saved["platform_led_done"]) == ("RAINBOW_SLOW", "CHASE")
    # the idle modes again, without waiting for the preview to end
    machine.wait_until(lambda: f"SetLED {LEDMode.RAINBOW_SLOW.value}" in machine.sent("SetLED")
                       and f"PlatformLED {PlatformLEDMode.OFF.value}" in machine.sent("PlatformLED"))


def test_an_older_board_offers_only_the_modes_it_shows(qtbot, folders):  # pylint: disable=unused-argument
    machine = make_machine(qtbot, version=40600)
    try:
        view = open_lighting(machine)
        assert "Funkeln" not in items(view, "led_idle")
        assert "Regenbogen" in items(view, "led_idle")
    finally:
        machine.stop()


def test_a_saved_mode_the_board_doesnt_show_is_still_listed(qtbot, folders):  # pylint: disable=unused-argument
    machine = Machine(qtbot)
    machine.fake.set_result_for_getter("GetFirmwareVersion", 40600)
    machine.config.led_done = "DRINK_READY"
    machine.start()
    try:
        view = open_lighting(machine)
        assert view.selector("led_done").text() == "Wellen von der Plattform"
        assert "Wellen von der Plattform" in items(view, "led_done")
        assert "Funkeln" not in items(view, "led_done")
    finally:
        machine.stop()
