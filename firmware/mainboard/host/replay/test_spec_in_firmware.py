"""The command table registers exactly the commands of the protocol spec (B-017).

Names, parameter counts and ranges come from protocol/protocol.yaml through
the generated firmware/shared/ProtocolSpec.h. The transcript replay checks
the behaviour (including the generated boundary cases); this checks that
addCommands() registers every spec command once, with its type and its
generated name, and no command the spec doesn't know.

Run from firmware/mainboard: python -m pytest host/replay
"""
import re
from pathlib import Path

import yaml

MAINBOARD_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = MAINBOARD_DIR.parents[1]
SPEC = yaml.safe_load((REPO_ROOT / "protocol" / "protocol.yaml").read_text(encoding="utf-8"))
COMMAND_TABLE = (MAINBOARD_DIR / "src" / "ProtocolCommands.cpp").read_text(encoding="utf-8")
HEADER = (MAINBOARD_DIR.parent / "shared" / "ProtocolSpec.h").read_text(encoding="utf-8")


def snake(name: str) -> str:
    """As protocol/generate.py names the macros: 'PlatformLED' -> 'platform_led'"""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def registered():
    """[(type, macro)] for every protocol.add<Type>Command(<macro>, ...) call"""
    return re.findall(r"protocol\.add(Do|Set|Get)Command\(\s*([A-Za-z_\"][^,]*),", COMMAND_TABLE)


def test_every_spec_command_is_registered_once_with_its_type():
    expected = sorted((command["type"].capitalize(), f"PROTOCOL_CMD_{snake(command['name']).upper()}")
                      for command in SPEC["commands"])
    assert sorted(registered()) == expected


def test_names_come_from_the_generated_header():
    for command in SPEC["commands"]:
        macro = f"PROTOCOL_CMD_{snake(command['name']).upper()}"
        assert f'#define {macro} "{command["name"]}"' in HEADER


def test_parameter_counts_are_checked_where_the_spec_says():
    for command in SPEC["commands"]:
        macro = f"PROTOCOL_{snake(command['name']).upper()}_PARAM_COUNT"
        checks = command.get("checks_parameter_count", True)
        assert (f"param_c == {macro}" in COMMAND_TABLE) == checks, command["name"]


def test_every_range_macro_is_used():
    """A limit in the spec that the firmware doesn't check would only show as a failing boundary case"""
    unused = [macro for macro in re.findall(r"#define (PROTOCOL_\w+_(?:MIN|MAX)) ", HEADER)
              if macro not in COMMAND_TABLE]
    assert not unused


def test_error_states_come_from_the_spec():
    state_machine = (MAINBOARD_DIR / "include" / "StateMachine.h").read_text(encoding="utf-8")
    assert "PROTOCOL_ERROR_STATES" in state_machine
    for error in SPEC["errors"]:
        assert f"    {error['cpp']} = {error['code']}," in HEADER
        assert error["cpp"] not in state_machine, f"{error['cpp']} is defined by hand as well"
