"""The LED modes per situation (B-055): which modes a board shows, the config
fields, what the states send, and the preview from the admin page."""
import io
import logging

import pytest

from barbot.logic.communication import Command, LEDMode, Mainboard, PlatformLEDMode
from barbot.logic.communication.connection.mockup import InstantClock, MainboardConnectionMockup
from barbot.logic.communication.protocol_spec import LED_MODE_SINCE
from barbot.logic.config.barbot_config import (
    BarBotConfig, PLATFORM_LIGHT_SETTINGS, STRIP_LIGHT_SETTINGS,
)
from barbot.logic.core import lighting, states
from barbot.logic.core.barbot_context import BarBotContext
from barbot.logic.core.lighting import LIGHT_PREVIEW_SEC, LightSituation
from barbot.logic.core.states import IdleState
from barbot.test.logic.test_state_protocol_errors import Machine, RecordingTime

RELEASE_V4_6_0 = 40600
RELEASE_V4_7_0 = 40700
DEVELOPMENT = 999999
NEW_STRIP_MODES = [LEDMode.BREATHING, LEDMode.RAINBOW_SLOW, LEDMode.DRINK_READY, LEDMode.TWINKLE,
                   LEDMode.COLOR_DRAFT, LEDMode.PROGRESS, LEDMode.COLOR_PULSE, LEDMode.ERROR_PULSE]


def connect(version, commit_answers=None):
    """A Mainboard connected to a fake that reports this version. A
    development build answers GetFirmwareCommit unless commit_answers says
    otherwise (v4.6.0 answers NAK)."""
    fake = MainboardConnectionMockup(clock=InstantClock())
    fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, version)
    fake.set_result_for_getter(Command.GET_FIRMWARE_COMMIT, 0x1a2b3c4)
    if commit_answers is not None:
        fake.script(Command.GET_FIRMWARE_COMMIT, *commit_answers)
    board = Mainboard(fake)
    assert board.connect(fake.find_bar_bot())
    return board


# --- which modes a board shows -------------------------------------------------

def test_the_new_strip_modes_came_with_v4_7_0():
    assert {mode for mode, since in LED_MODE_SINCE.items() if since is not None} == set(NEW_STRIP_MODES)
    assert {LED_MODE_SINCE[mode] for mode in NEW_STRIP_MODES} == {(4, 7, 0)}


@pytest.mark.parametrize("version, commit_answers, supported", [
    (RELEASE_V4_6_0, None, False),
    (RELEASE_V4_7_0, None, True),
    (DEVELOPMENT, None, True),
    # v4.6.0 reports v99.99.99 too, but doesn't know GetFirmwareCommit
    (DEVELOPMENT, [f"NAK {Command.GET_FIRMWARE_COMMIT}"] * 3, False),
])
def test_new_strip_modes_only_on_new_enough_firmware(version, commit_answers, supported):
    board = connect(version, commit_answers)
    for mode in NEW_STRIP_MODES:
        assert board.supports_led_mode(mode) is supported
    # the modes every firmware knows
    assert board.supports_led_mode(LEDMode.RAINBOW)
    assert all(board.supports_platform_led_mode(mode) for mode in PlatformLEDMode)
    expected = list(LEDMode) if supported else [mode for mode in LEDMode if mode not in NEW_STRIP_MODES]
    assert lighting.supported_strip_modes(board) == expected
    assert lighting.supported_platform_modes(board) == list(PlatformLEDMode)


def test_a_board_without_an_answer_shows_only_the_old_modes():
    board = Mainboard(MainboardConnectionMockup(clock=InstantClock()))
    assert not board.supports_led_mode(LEDMode.TWINKLE)
    assert board.supports_led_mode(LEDMode.OFF)


def test_a_lost_version_forgets_the_commit_answer():
    board = connect(DEVELOPMENT)
    assert board.supports_led_mode(LEDMode.TWINKLE)
    board._connection.script(Command.GET_FIRMWARE_VERSION, *[f"NAK {Command.GET_FIRMWARE_VERSION}"] * 3)
    assert not board.read_firmware_version()
    assert not board.supports_led_mode(LEDMode.TWINKLE)


# --- config ----------------------------------------------------------------------

def test_the_defaults():
    config = BarBotConfig(load_on_init=False)
    assert (config.led_idle, config.led_mixing, config.led_done) == \
        ("RAINBOW", "COLOR_DRAFT", "POSITION_WATERFALL")
    assert (config.led_crushing, config.led_stirring, config.led_sugar, config.led_error) == \
        ("COLOR_PULSE", "COLOR_PULSE", "COLOR_PULSE", "ERROR_PULSE")
    assert (config.platform_led_idle, config.platform_led_place_glass, config.platform_led_mixing,
            config.platform_led_done) == ("OFF", "BLINK", "CHASE", "BLINK")
    assert set(STRIP_LIGHT_SETTINGS) == set(lighting.STRIP_SETTING.values())
    assert set(PLATFORM_LIGHT_SETTINGS) == set(lighting.PLATFORM_SETTING.values())


def test_chosen_modes_are_saved_and_loaded():
    config = BarBotConfig(load_on_init=False)
    config.led_idle = "TWINKLE"
    config.platform_led_done = "PULSING"
    stream = io.StringIO()
    config.save(stream)
    loaded = BarBotConfig(load_on_init=False)
    loaded.load(io.StringIO(stream.getvalue()))
    assert (loaded.led_idle, loaded.platform_led_done) == ("TWINKLE", "PULSING")


@pytest.mark.parametrize("field, value", [
    ("led_idle", "DISCO"),
    ("led_mixing", "CHASE"),            # a platform mode, not a strip mode
    ("platform_led_idle", "RAINBOW"),   # a strip mode, not a platform mode
    ("platform_led_mixing", "off"),     # names are upper case
])
def test_an_unknown_mode_in_the_file_falls_back_to_the_default(caplog, field, value):
    config = BarBotConfig(load_on_init=False)
    with caplog.at_level(logging.WARNING):
        config.load(io.StringIO(f"{field}: {value}\n"))
    assert getattr(config, field) == getattr(BarBotConfig, field)
    assert f"Config '{field}'" in caplog.text


def test_old_firmware_shows_what_the_machine_always_did():
    """The defaults of B-056 need v4.7.0. Before, the strip showed the waves to
    the pump the whole time it was mixing."""
    config = BarBotConfig(load_on_init=False)
    board = connect(RELEASE_V4_6_0)
    assert {situation: lighting.strip_mode(config, board, situation) for situation in LightSituation} == {
        LightSituation.IDLE: LEDMode.RAINBOW,
        LightSituation.PLACE_GLASS: None,
        LightSituation.MIXING: LEDMode.DRAFT_POSITION,
        LightSituation.DONE: LEDMode.POSITION_WATERFALL,
        LightSituation.CRUSHING: LEDMode.DRAFT_POSITION,
        LightSituation.STIRRING: LEDMode.DRAFT_POSITION,
        LightSituation.SUGAR: LEDMode.DRAFT_POSITION,
        LightSituation.ERROR: LEDMode.DRAFT_POSITION,
    }
    assert set(lighting.OLD_FIRMWARE_DEFAULT) == {
        field for field in STRIP_LIGHT_SETTINGS if not board.supports_led_mode(LEDMode[getattr(BarBotConfig, field)])}


@pytest.mark.parametrize("argb, rgb", [
    (0xFFFF0000, (255, 0, 0)),
    (0x80402010, (255, 128, 64)),     # dark colours are shown as bright as possible
    (0xFF000000, (255, 255, 255)),    # black would be off
    (0x55FFFFFF, (255, 255, 255)),    # the alpha doesn't matter
])
def test_the_strip_colour_of_an_ingredient(argb, rgb):
    assert lighting.strip_color(argb) == rgb


# --- the mode of a situation ---------------------------------------------------------

def test_the_strip_keeps_its_mode_while_waiting_for_a_glass():
    board = connect(RELEASE_V4_7_0)
    config = BarBotConfig(load_on_init=False)
    assert lighting.strip_mode(config, board, LightSituation.PLACE_GLASS) is None
    assert lighting.platform_mode(config, board, LightSituation.PLACE_GLASS) == PlatformLEDMode.BLINK


def test_a_mode_the_board_doesnt_show_falls_back_to_the_default():
    config = BarBotConfig(load_on_init=False)
    config.led_idle = "TWINKLE"
    assert lighting.strip_mode(config, connect(RELEASE_V4_7_0), LightSituation.IDLE) == LEDMode.TWINKLE
    assert lighting.strip_mode(config, connect(RELEASE_V4_6_0), LightSituation.IDLE) == LEDMode.RAINBOW


def test_a_name_set_at_runtime_that_isnt_a_mode_falls_back_to_the_default():
    config = BarBotConfig(load_on_init=False)
    config.led_done = "DISCO"
    config.platform_led_done = "DISCO"
    board = connect(RELEASE_V4_7_0)
    assert lighting.strip_mode(config, board, LightSituation.DONE) == LEDMode.POSITION_WATERFALL
    assert lighting.platform_mode(config, board, LightSituation.DONE) == PlatformLEDMode.BLINK


# --- what the states send --------------------------------------------------------------

@pytest.fixture(name="machine")
def fixture_machine(monkeypatch):
    clock = RecordingTime()
    monkeypatch.setattr(states, "time", clock)
    machine = Machine()
    machine.clock = clock
    # a board new enough for every mode
    machine.fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, RELEASE_V4_7_0)
    assert machine.board.read_firmware_version()
    config = machine.state._config
    config.led_idle, config.platform_led_idle = "TWINKLE", "PULSING"
    config.platform_led_place_glass = "ROTATE"
    config.led_mixing, config.platform_led_mixing = "RAINBOW_SLOW", "CONTINOUS"
    config.led_done, config.platform_led_done = "DRINK_READY", "CHASE"
    return machine


def light_lines(machine):
    return [line for line in machine.fake.sent_lines if line.split()[0] in ("SetLED", "PlatformLED")]


def idle_state(machine):
    old = machine.state
    return IdleState(old._config, old._ports, machine.board, machine.context)


def test_idle_shows_the_chosen_modes(machine):
    idle_state(machine).on_enter()
    assert light_lines(machine) == [f"PlatformLED {PlatformLEDMode.PULSING.value}",
                                    f"SetLED {LEDMode.TWINKLE.value}"]


def test_waiting_for_a_glass_shows_the_chosen_platform_mode(machine):
    machine.fake.set_result_for_getter("HasGlas", 0)
    machine.user.answer = states.UserInputType.NO
    assert machine.state._wait_for_glass() is False
    assert light_lines(machine) == [f"PlatformLED {PlatformLEDMode.ROTATE.value}"]


def test_mixing_and_done_show_the_chosen_modes(machine):
    from barbot.test.logic.test_mixing_sequence import order
    from barbot.test.logic.test_state_protocol_errors import GIN
    machine.context.on_mixing_finished = lambda recipe: None
    order(machine, (GIN, 2))
    machine.state.update()
    assert light_lines(machine) == [
        f"PlatformLED {PlatformLEDMode.ROTATE.value}",   # the start, as always
        f"PlatformLED {PlatformLEDMode.CONTINOUS.value}",
        f"SetLED {LEDMode.RAINBOW_SLOW.value}",
        f"SetLED {LEDMode.RAINBOW_SLOW.value}",          # the step of the gin
        f"PlatformLED {PlatformLEDMode.CHASE.value}",
        f"SetLED {LEDMode.DRINK_READY.value}",
        f"PlatformLED {PlatformLEDMode.PULSING.value}",  # the idle mode after 4 s
    ]


def strip_lines(machine):
    return [line for line in machine.fake.sent_lines
            if line.split()[0] in ("SetLED", "SetLEDColor", "SetLEDProgress", "Draft", "Sugar", "Mix", "Crush")]


def test_each_step_shows_its_colour_and_the_progress(machine):
    """B-056: pouring in the ingredient's colour, the progress of the whole
    drink, and the effects at the stations"""
    from barbot.logic.config import get_ingredient_by_identifier
    from barbot.test.logic.test_mixing_sequence import order
    from barbot.test.logic.test_state_protocol_errors import GIN
    config = machine.state._config
    config.led_mixing, config.led_crushing = "COLOR_DRAFT", "PROGRESS"
    config.led_stirring, config.led_sugar = "COLOR_PULSE", "COLOR_PULSE"
    config.stirrer_connected = True
    machine.context.on_mixing_finished = lambda recipe: None
    stir = get_ingredient_by_identifier("ruehren")
    sugar = get_ingredient_by_identifier("zucker")
    order(machine, (GIN, 2), (sugar, 1), (stir, 1), ice=True)
    machine.state.update()
    gin, white = lighting.strip_color(GIN.color), lighting.strip_color(sugar.color)
    stir_color = lighting.strip_color(stir.color)
    ice = lighting.CRUSHING_COLOR
    weight = int(config.sugar_per_unit)
    assert strip_lines(machine) == [
        f"SetLED {LEDMode.COLOR_DRAFT.value}",          # the start of mixing
        "SetLEDColor {} {} {}".format(*gin), "SetLEDProgress 0", f"SetLED {LEDMode.COLOR_DRAFT.value}",
        "Draft 0 20",
        "SetLEDColor {} {} {}".format(*white), "SetLEDProgress 25", f"SetLED {LEDMode.COLOR_PULSE.value}",
        f"Sugar {weight}",
        "SetLEDColor {} {} {}".format(*stir_color), "SetLEDProgress 50", f"SetLED {LEDMode.COLOR_PULSE.value}",
        f"Mix {states.stirring_seconds(config.stirring_time)}",
        "SetLEDColor {} {} {}".format(*ice), "SetLEDProgress 75", f"SetLED {LEDMode.PROGRESS.value}",
        f"Crush {config.ice_amount}",
        f"SetLED {LEDMode.DRINK_READY.value}",
    ]
    assert machine.fake.refused_lines == []


def test_an_empty_pump_pulses_red_until_it_goes_on(machine):
    from barbot.test.logic.test_mixing_sequence import order
    from barbot.test.logic.test_state_protocol_errors import GIN
    config = machine.state._config
    config.led_mixing, config.led_error = "COLOR_DRAFT", "ERROR_PULSE"
    machine.context.on_mixing_finished = lambda recipe: None
    machine.fake.script(Command.DRAFT, f"ACK {Command.DRAFT}", f"ERROR {Command.DRAFT} 33 12")
    machine.user.answer = states.UserInputType.YES
    order(machine, (GIN, 2))
    machine.state.update()
    lines = strip_lines(machine)
    first = lines.index("Draft 0 20")
    assert lines[first + 1:first + 3] == [f"SetLED {LEDMode.ERROR_PULSE.value}",
                                          "SetLEDColor {} {} {}".format(*lighting.strip_color(GIN.color))]
    assert lines[first + 3:first + 6] == ["SetLEDProgress 0", f"SetLED {LEDMode.COLOR_DRAFT.value}", "Draft 0 12"]


def test_old_firmware_gets_no_colour_or_progress(machine):
    from barbot.test.logic.test_mixing_sequence import order
    from barbot.test.logic.test_state_protocol_errors import GIN
    machine.fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, RELEASE_V4_6_0)
    assert machine.board.read_firmware_version()
    machine.context.on_mixing_finished = lambda recipe: None
    order(machine, (GIN, 2), ice=True)
    machine.state.update()
    assert not [line for line in machine.fake.sent_lines if line.startswith(("SetLEDColor", "SetLEDProgress"))]
    assert machine.fake.refused_lines == []


def test_startup_sends_the_idle_strip_mode(machine):
    state = states.StartupState(machine.state._config, machine.state._ports, machine.board, machine.context)
    machine.fake.set_result_for_getter(Command.GET_FIRMWARE_VERSION, RELEASE_V4_7_0)
    state.update()
    assert f"SetLED {LEDMode.TWINKLE.value}" in light_lines(machine)


# --- the preview ---------------------------------------------------------------------------

def run_idle(machine, state, steps=1):
    for _ in range(steps):
        assert state.update() is None


def test_a_preview_returns_to_the_idle_modes_after_its_time(machine):
    state = idle_state(machine)
    state.on_enter()
    machine.fake.sent_lines.clear()
    machine.context.light_preview_sec = LIGHT_PREVIEW_SEC
    run_idle(machine, state)
    assert light_lines(machine) == []
    machine.clock.now += LIGHT_PREVIEW_SEC - 0.5
    run_idle(machine, state)
    assert light_lines(machine) == []
    machine.clock.now += 1
    run_idle(machine, state)
    assert light_lines(machine) == [f"PlatformLED {PlatformLEDMode.PULSING.value}",
                                    f"SetLED {LEDMode.TWINKLE.value}"]
    # once only
    machine.clock.now += 100
    run_idle(machine, state)
    assert len(light_lines(machine)) == 2


def test_ending_a_preview_shows_the_idle_modes_at_once(machine):
    state = idle_state(machine)
    state.on_enter()
    machine.fake.sent_lines.clear()
    machine.context.light_preview_sec = LIGHT_PREVIEW_SEC
    run_idle(machine, state)
    machine.context.light_preview_sec = 0
    run_idle(machine, state)
    assert len(light_lines(machine)) == 2


def test_entering_idle_drops_a_pending_preview(machine):
    machine.context.light_preview_sec = LIGHT_PREVIEW_SEC
    state = idle_state(machine)
    state.on_enter()
    assert machine.context.light_preview_sec is None
    machine.fake.sent_lines.clear()
    machine.clock.now += 100
    run_idle(machine, state)
    assert light_lines(machine) == []


def test_the_context_starts_without_a_preview():
    assert BarBotContext().light_preview_sec is None
