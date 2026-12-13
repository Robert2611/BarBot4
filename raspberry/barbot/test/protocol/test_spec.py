"""The protocol spec (protocol/protocol.yaml) and its generated files (B-017).

The generated files must be up to date, the generator must refuse an
inconsistent spec, the boundary transcript must cover every parameter limit,
and the Python side must take its values from the spec.
"""
import copy
import importlib.util
import shutil

import pytest

from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import (
    BoardType, Command, COMMANDS, ErrorType, FirmwareVersion, LEDMode, PlatformLEDMode,
    decode_firmware_version, is_mainboard_error,
)
from barbot.logic.communication.connection.mockup import MainboardConnectionMockup

from .transcripts import REPO_ROOT, load_cases

GENERATOR_PATH = REPO_ROOT / "protocol" / "generate.py"


def load_generator():
    spec = importlib.util.spec_from_file_location("protocol_generate", GENERATOR_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


generate = load_generator()
SPEC = generate.load_spec()


# --- generated files ---------------------------------------------------------

def test_generated_files_are_up_to_date():
    """CI fails here when protocol.yaml changed without running the generator"""
    assert generate.outdated_files() == [], "run `python protocol/generate.py` and commit the result"


def test_check_reports_outdated_files(tmp_path):
    (tmp_path / "protocol").mkdir()
    shutil.copy(REPO_ROOT / "protocol" / "protocol.yaml", tmp_path / "protocol" / "protocol.yaml")
    assert sorted(generate.outdated_files(tmp_path)) == sorted(generate.render_all(SPEC))


def test_check_command_line():
    assert generate.main(["--check"]) == 0


def test_generation_is_stable():
    assert generate.render_all(copy.deepcopy(SPEC)) == generate.render_all(SPEC)


# --- the generator refuses an inconsistent spec --------------------------------

def command(spec, name):
    return next(command for command in spec["commands"] if command["name"] == name)


def break_off_name(spec):
    spec["led_modes"][0]["name"] = False  # what YAML makes of a bare OFF


def duplicate_error_code(spec):
    spec["errors"][1]["code"] = spec["errors"][0]["code"]


def error_code_in_state_range(spec):
    spec["errors"][0]["code"] = 32


def pi_error_in_mainboard_range(spec):
    spec["pi_errors"][1]["code"] = 50


def example_out_of_range(spec):
    command(spec, "Draft")["parameters"][1]["example"] = 400


def min_above_max(spec):
    command(spec, "Delay")["parameters"][0]["min"] = 5000


def duplicate_command(spec):
    spec["commands"].append(copy.deepcopy(command(spec, "Delay")))


def command_named_abort(spec):
    command(spec, "Delay")["name"] = "ABORT"


def unknown_command_key(spec):
    command(spec, "Delay")["range"] = [1, 4999]


def unknown_parameter_key(spec):
    command(spec, "Delay")["parameters"][0]["maximum"] = 4999


def bad_since(spec):
    command(spec, "IsIdle")["since"] = "4.4"


def set_with_result(spec):
    command(spec, "SetSpeed")["result"] = "nothing"


def duplicate_board_address(spec):
    spec["i2c"]["boards"][1]["address"] = spec["i2c"]["boards"][0]["address"]


def board_command_is_ping(spec):
    spec["i2c"]["boards"][0]["commands"]["HAS_NEW_DATA"] = spec["i2c"]["ping_command"]


def nonzero_example_zero(spec):
    command(spec, "SetBalanceCalibration")["parameters"][0]["example"] = 0


def led_mode_gap(spec):
    # the firmware takes every value below LED_TYPE_COUNT as a known mode
    spec["led_modes"][-1]["value"] = len(spec["led_modes"])


def led_mode_bad_since(spec):
    spec["led_modes"][-1]["since"] = "4.7"


def led_mode_unknown_key(spec):
    spec["platform_led_modes"][0]["colour"] = "green"


def platform_led_mode_not_from_zero(spec):
    for mode in spec["platform_led_modes"]:
        mode["value"] += 1


@pytest.mark.parametrize("damage", [
    break_off_name, duplicate_error_code, error_code_in_state_range, pi_error_in_mainboard_range,
    example_out_of_range, min_above_max, duplicate_command, command_named_abort, unknown_command_key,
    unknown_parameter_key, bad_since, set_with_result, duplicate_board_address, board_command_is_ping,
    nonzero_example_zero, led_mode_gap, platform_led_mode_not_from_zero,
    led_mode_bad_since, led_mode_unknown_key,
], ids=lambda damage: damage.__name__)
def test_inconsistent_spec_is_refused(damage):
    spec = copy.deepcopy(SPEC)
    damage(spec)
    with pytest.raises(generate.SpecError):
        generate.check_spec(spec)


def test_snake_case_names():
    assert generate.snake("PlatformLED") == "platform_led"
    assert generate.snake("SetBalanceCalibration") == "set_balance_calibration"
    assert generate.snake("GetFirmwareVersion") == "get_firmware_version"


# --- boundary cases ------------------------------------------------------------

def test_every_parameter_limit_has_boundary_cases():
    """Just inside and just outside every limit, replayed on both sides"""
    exchanged = {}
    for case in load_cases():
        if case.get("boundary"):
            exchanged[case["exchange"][0]["pi"]] = case["boundary"]
    missing = []
    for spec in COMMANDS.values():
        for index, parameter in enumerate(spec.parameters):
            values = []
            if parameter.minimum is not None:
                values += [parameter.minimum, parameter.minimum - 1]
            if parameter.maximum is not None:
                values += [parameter.maximum, parameter.maximum + 1]
            if parameter.nonzero:
                values += [-1, 0, 1]
            for value in values:
                arguments = [other.example for other in spec.parameters]
                arguments[index] = value
                line = " ".join([spec.name] + [str(argument) for argument in arguments])
                expected = "accepted" if parameter.accepts(value) else "rejected"
                if exchanged.get(line) != expected:
                    missing.append(f"{line}: {expected}")
    assert not missing, "\n".join(missing)


def test_every_limited_parameter_has_a_limit_case():
    """A parameter without limits is accepted whatever it is (SetBalanceOffset)"""
    unlimited = [f"{spec.name} {parameter.name}" for spec in COMMANDS.values() for parameter in spec.parameters
                 if parameter.minimum is None and parameter.maximum is None and not parameter.nonzero]
    assert unlimited == ["SetBalanceOffset offset"]


def test_accepted_boundary_cases_answer_ack():
    for case in load_cases():
        if case.get("boundary"):
            name = case["exchange"][0]["pi"].split()[0]
            answer = "ACK" if case["boundary"] == "accepted" else "NAK"
            assert case["exchange"][1] == {"board": f"{answer} {name}"}, case["name"]


# --- the Python side uses the spec -----------------------------------------------

def test_error_codes_match_the_spec():
    for error in SPEC["errors"]:
        assert ErrorType[error["python"]].value == error["code"]
        assert is_mainboard_error(ErrorType[error["python"]])
    for error in SPEC["pi_errors"]:
        assert ErrorType[error["python"]].value == error["code"]
        assert not is_mainboard_error(ErrorType[error["python"]])
    assert len(ErrorType) == len(SPEC["errors"]) + len(SPEC["pi_errors"])


def test_boards_and_led_modes_match_the_spec():
    assert {board.name: board.value for board in BoardType} == \
        {board["name"]: board["address"] for board in SPEC["i2c"]["boards"]}
    assert {mode.name: mode.value for mode in LEDMode} == {mode["name"]: mode["value"] for mode in SPEC["led_modes"]}
    assert {mode.name: mode.value for mode in PlatformLEDMode} == \
        {mode["name"]: mode["value"] for mode in SPEC["platform_led_modes"]}


def test_led_mode_since_matches_the_spec():
    """Mainboard.supports_led_mode reads the generated since of each mode (B-055)"""
    from barbot.logic.communication.protocol_spec import LED_MODE_SINCE, PLATFORM_LED_MODE_SINCE
    for since, key in ((LED_MODE_SINCE, "led_modes"), (PLATFORM_LED_MODE_SINCE, "platform_led_modes")):
        assert {mode.name: value for mode, value in since.items()} == {
            mode["name"]: generate.parse_version(mode["since"]) if "since" in mode else None
            for mode in SPEC[key]}


def test_led_mode_counts_are_generated():
    """The firmware turns the LEDs off for a mode at or above the count (B-054)"""
    header = generate.render_cpp(SPEC)
    assert f"#define LED_TYPE_COUNT {len(SPEC['led_modes'])}" in header
    assert f"#define BALANCE_LED_TYPE_COUNT {len(SPEC['platform_led_modes'])}" in header


def test_command_names_match_the_spec():
    assert [spec.name for spec in COMMANDS.values()] == [command["name"] for command in SPEC["commands"]]
    assert Command.PLATFORM_LED == "PlatformLED"
    assert COMMANDS[Command.DRAFT].parameters[1].maximum == 399


def test_mockup_knows_every_command():
    commands = MainboardConnectionMockup().commands
    for spec in COMMANDS.values():
        assert commands[spec.name] == [spec.type.upper(), len(spec.parameters)]
    assert set(commands) == set(COMMANDS) | {SPEC["abort"]}


@pytest.mark.parametrize("version, supported", [
    (FirmwareVersion(0, 0, 0), False),
    (FirmwareVersion(4, 3, 99), False),
    (FirmwareVersion(4, 4, 0), True),
    (FirmwareVersion(99, 99, 99), True),
    (None, False),
])
def test_is_idle_is_gated_on_its_since_version(version, supported):
    mainboard = Mainboard(MainboardConnectionMockup())
    mainboard._firmware_version = version
    assert command(SPEC, "IsIdle")["since"] == "v4.4.0"
    assert mainboard.supports_is_idle_command is supported


def test_firmware_version_encoding_matches_the_spec():
    factors = SPEC["firmware_version"]
    value = 4 * factors["major_factor"] + 7 * factors["minor_factor"] + 3
    assert decode_firmware_version(value) == FirmwareVersion(4, 7, 3)
    assert decode_firmware_version(value)._to_int() == value
