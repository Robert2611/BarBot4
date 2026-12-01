#!/usr/bin/env python3
"""Generate the protocol files from protocol/protocol.yaml.

    python protocol/generate.py           write the generated files
    python protocol/generate.py --check   only check that they are up to date (CI)

The generated files are committed. Nothing is generated during `pio run` or
`pip install`. Only needs PyYAML.
"""
import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional

import yaml

PROTOCOL_DIR = Path(__file__).resolve().parent
REPO_ROOT = PROTOCOL_DIR.parent
SPEC_PATH = PROTOCOL_DIR / "protocol.yaml"

CPP_HEADER = "firmware/shared/ProtocolSpec.h"
PYTHON_MODULE = "raspberry/barbot/logic/communication/protocol_spec.py"
MARKDOWN_PAGE = "protocol/PROTOCOL.md"
BOUNDARY_TRANSCRIPT = "protocol/transcripts/boundaries.yaml"

# the firmware's BarBotState_t: states below, errors above this value
ERROR_STATE_BASE = 32
# Mainboard.MAX_RETRIES: the Pi sends a refused command this often
PI_TRIES_ON_NAK = 3
COMMAND_TYPES = ("do", "set", "get")

DO_NOT_EDIT = "Generated from protocol/protocol.yaml by protocol/generate.py. Do not edit."


class SpecError(ValueError):
    """The spec is inconsistent"""


# --- loading and checking -------------------------------------------------------

def load_spec(path: Path = SPEC_PATH) -> dict:
    """Read and check the spec"""
    with open(path, encoding="utf-8") as file:
        spec = yaml.safe_load(file)
    check_spec(spec)
    return spec


def parse_version(text: str) -> tuple:
    """'v4.4.0' -> (4, 4, 0)"""
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", str(text))
    if not match:
        raise SpecError(f"version {text!r} is not v<major>.<minor>.<patch>")
    return tuple(int(part) for part in match.groups())


def _require(condition: bool, message: str):
    if not condition:
        raise SpecError(message)


def _check_unique(values, what: str):
    seen = set()
    for value in values:
        _require(value not in seen, f"duplicate {what}: {value!r}")
        seen.add(value)


def check_parameter(command: str, parameter: dict):
    """A parameter's limits must be consistent with its example"""
    where = f"{command} {parameter.get('name')}"
    _require(re.fullmatch(r"[a-z_]+", str(parameter.get("name", ""))) is not None, f"{where}: bad name")
    _require(set(parameter) <= {"name", "unit", "min", "max", "nonzero", "example"},
             f"{where}: unknown keys {sorted(set(parameter) - {'name', 'unit', 'min', 'max', 'nonzero', 'example'})}")
    minimum, maximum = parameter.get("min"), parameter.get("max")
    for limit in (minimum, maximum):
        _require(limit is None or type(limit) is int, f"{where}: limits must be whole numbers")
    _require(minimum is None or maximum is None or minimum <= maximum, f"{where}: min > max")
    example = parameter.get("example")
    _require(type(example) is int, f"{where}: needs a whole-number example")
    _require(accepts(parameter, example), f"{where}: example {example} is out of range")


def check_spec(spec: dict):
    """Raise SpecError when the spec is inconsistent"""
    factors = spec["firmware_version"]
    _require(factors["major_factor"] > factors["minor_factor"] * 99 and factors["minor_factor"] >= 100,
             "the version factors must leave room for minor and patch up to 99")
    _require(re.fullmatch(r"[A-Z]+", str(spec.get("abort", ""))) is not None, "abort must be an upper-case word")

    commands = spec["commands"]
    _check_unique([command["name"] for command in commands] + [spec["abort"]], "command name")
    for command in commands:
        name = command["name"]
        _require(re.fullmatch(r"[A-Z][A-Za-z]*", name) is not None, f"{name}: bad command name")
        unknown = set(command) - {"name", "type", "description", "parameters", "result", "since",
                                  "checks_parameter_count", "error_parameter"}
        _require(not unknown, f"{name}: unknown keys {sorted(unknown)}")
        _require(command.get("type") in COMMAND_TYPES, f"{name}: type must be one of {COMMAND_TYPES}")
        _require(bool(command.get("description")), f"{name}: needs a description")
        _require(isinstance(command.get("parameters"), list), f"{name}: needs a parameter list")
        _require((command["type"] == "get") == ("result" in command), f"{name}: Get commands, and only they, have a result")
        if "since" in command:
            parse_version(command["since"])
        _check_unique([parameter["name"] for parameter in command["parameters"]], f"parameter of {name}")
        for parameter in command["parameters"]:
            check_parameter(name, parameter)

    errors = spec["errors"]
    for error in errors:
        _require(type(error["code"]) is int and error["code"] > ERROR_STATE_BASE,
                 f"{error['python']}: mainboard error codes are above {ERROR_STATE_BASE}")
        _require(error["cpp"].startswith("Error"), f"{error['cpp']}: C++ error states start with 'Error'")
    for error in spec["pi_errors"]:
        _require(error["code"] == 0 or error["code"] > 100, f"{error['python']}: Pi error codes are 0 or above 100")
    all_errors = errors + spec["pi_errors"]
    _check_unique([error["code"] for error in all_errors], "error code")
    _check_unique([error["python"] for error in all_errors], "Python error name")
    _check_unique([error["cpp"] for error in errors], "C++ error name")
    for error in all_errors:
        _require(re.fullmatch(r"[A-Z][A-Z0-9_]*", error["python"]) is not None, f"{error['python']}: bad name")
        _require(bool(error.get("description")), f"{error['python']}: needs a description")

    for key in ("led_modes", "platform_led_modes"):
        for mode in spec[key]:
            _require(isinstance(mode["name"], str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", mode["name"]) is not None,
                     f"{key}: bad name {mode['name']!r} (quote words YAML reads as booleans, like OFF)")
            _require(type(mode["value"]) is int, f"{key}: {mode['name']} needs a whole-number value")
        _check_unique([mode["value"] for mode in spec[key]], f"value in {key}")
        _check_unique([mode["name"] for mode in spec[key]], f"name in {key}")

    i2c = spec["i2c"]
    boards = i2c["boards"]
    _check_unique([board["name"] for board in boards], "board name")
    _check_unique([board["address"] for board in boards], "board address")
    for board in boards:
        _require(isinstance(board["name"], str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", board["name"]) is not None,
                 f"bad board name {board['name']!r}")
        _require(0 < board["address"] < 0x78, f"{board['name']}: I2C addresses are 1..119")
        for name in list(board["commands"]) + list(board.get("errors", {})):
            _require(isinstance(name, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", name) is not None,
                     f"{board['name']}: bad name {name!r} (quote words YAML reads as booleans, like OFF)")
        _check_unique(board["commands"].values(), f"command byte of {board['name']}")
        for byte in board["commands"].values():
            _require(0 <= byte <= 255 and byte != i2c["ping_command"],
                     f"{board['name']}: command bytes are 0..255 without the ping command")
        _check_unique(board.get("errors", {}).values(), f"error value of {board['name']}")


def accepts(parameter: dict, value: int) -> bool:
    """Whether the firmware accepts this value for the parameter"""
    if parameter.get("min") is not None and value < parameter["min"]:
        return False
    if parameter.get("max") is not None and value > parameter["max"]:
        return False
    return not (parameter.get("nonzero") and value == 0)


def snake(name: str) -> str:
    """'SetBalanceCalibration' -> 'set_balance_calibration', 'PlatformLED' -> 'platform_led'"""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", name).lower()


def checks_parameter_count(command: dict) -> bool:
    return command.get("checks_parameter_count", True)


# --- C++ --------------------------------------------------------------------------

def _cpp_string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_cpp(spec: dict) -> str:
    """firmware/shared/ProtocolSpec.h"""
    out = [f"// {DO_NOT_EDIT}",
           "// Values shared by the Pi, the mainboard and the extension boards.",
           "#ifndef BARBOT_PROTOCOL_SPEC_H",
           "#define BARBOT_PROTOCOL_SPEC_H",
           "",
           "// --- firmware version: v<major>.<minor>.<patch> as one number",
           f"#define FIRMWARE_VERSION_MAJOR_FACTOR {spec['firmware_version']['major_factor']}L",
           f"#define FIRMWARE_VERSION_MINOR_FACTOR {spec['firmware_version']['minor_factor']}L",
           "",
           "// --- Pi <-> mainboard commands (Bluetooth, text)",
           "// PROTOCOL_CMD_<NAME>: the name on the wire",
           "// PROTOCOL_<NAME>_PARAM_COUNT: the number of parameters",
           "// PROTOCOL_<NAME>_<PARAMETER>_MIN/_MAX: the accepted range, inclusive",
           f"#define PROTOCOL_CMD_ABORT {_cpp_string(spec['abort'])}",
           ]
    for command in spec["commands"]:
        prefix = f"PROTOCOL_{snake(command['name']).upper()}"
        out.append("")
        out.append(f"// {command['type'].capitalize()}: {command['description'].strip()}")
        out.append(f"#define PROTOCOL_CMD_{snake(command['name']).upper()} {_cpp_string(command['name'])}")
        if checks_parameter_count(command):
            out.append(f"#define {prefix}_PARAM_COUNT {len(command['parameters'])}")
        for parameter in command["parameters"]:
            for key, suffix in (("min", "MIN"), ("max", "MAX")):
                if parameter.get(key) is not None:
                    out.append(f"#define {prefix}_{parameter['name'].upper()}_{suffix} {parameter[key]}L")
    out += ["",
            f"// --- error codes: the error states of BarBotState_t, after Error = {ERROR_STATE_BASE}",
            "// (firmware/mainboard/include/StateMachine.h). Never renumbered.",
            "#define PROTOCOL_ERROR_STATES \\"]
    for error in spec["errors"]:
        out.append(f"    {error['cpp']} = {error['code']}, /* {error['description']} */ \\")
    out.append("")
    out += ["// --- mainboard LED strip modes (SetLED)", "enum LEDType", "{"]
    out += [f"    LED_TYPE_{mode['name']} = {mode['value']}," for mode in spec["led_modes"]]
    out += ["};", "", "// --- platform LED modes (PlatformLED, balance board)"]
    out += [f"#define BALANCE_LED_TYPE_{mode['name']} {mode['value']}" for mode in spec["platform_led_modes"]]
    out += ["", "// --- I2C: mainboard <-> extension boards",
            f"#define WIREPROTOCOL_CMD_PING {spec['i2c']['ping_command']}"]
    for board in spec["i2c"]["boards"]:
        out.append("")
        out.append(f"// {board['name'].capitalize()}: {board['description']}")
        out.append(f"#define {board['name']}_BOARD_ADDRESS 0x{board['address']:02X}")
        out += [f"#define {board['name']}_CMD_{name} {value}" for name, value in board["commands"].items()]
        out += [f"#define {board['name']}_ERROR_{name} {value}" for name, value in board.get("errors", {}).items()]
    out += ["", "#endif", ""]
    return "\n".join(out)


# --- Python -----------------------------------------------------------------------

def _py_enum(name: str, doc: str, members: List[tuple]) -> List[str]:
    out = ["", "", f"class {name}(Enum):", f'    """{doc}"""']
    for member, value, comment in members:
        out.append(f"    {member} = {value}" + (f"  # {comment}" if comment else ""))
    return out


def render_python(spec: dict) -> str:
    """raspberry/barbot/logic/communication/protocol_spec.py"""
    out = [f'"""The Pi <-> mainboard protocol. {DO_NOT_EDIT}',
           "",
           "Change protocol/protocol.yaml and run `python protocol/generate.py`.",
           '"""',
           "from enum import Enum",
           "from typing import Dict, NamedTuple, Optional, Tuple",
           "",
           f"FIRMWARE_VERSION_MAJOR_FACTOR = {spec['firmware_version']['major_factor']}",
           f"FIRMWARE_VERSION_MINOR_FACTOR = {spec['firmware_version']['minor_factor']}",
           "",
           "# the line that stops a running Do command",
           f"ABORT = {spec['abort']!r}",
           "",
           "",
           "class Parameter(NamedTuple):",
           '    """A command parameter and the values the firmware accepts"""',
           "    name: str",
           "    unit: str",
           "    minimum: Optional[int]",
           "    maximum: Optional[int]",
           "    nonzero: bool",
           "    example: int",
           "",
           "    def accepts(self, value: int) -> bool:",
           '        """Whether the firmware accepts this value"""',
           "        return ((self.minimum is None or value >= self.minimum)",
           "                and (self.maximum is None or value <= self.maximum)",
           "                and not (self.nonzero and value == 0))",
           "",
           "",
           "class CommandSpec(NamedTuple):",
           '    """A command: its type (do, set, get), parameters and the first firmware that knows it"""',
           "    name: str",
           "    type: str",
           "    parameters: Tuple[Parameter, ...]",
           "    checks_parameter_count: bool",
           "    since: Optional[Tuple[int, int, int]]",
           "",
           "",
           "class Command:",
           '    """The command names on the wire"""']
    for command in spec["commands"]:
        out.append(f"    {snake(command['name']).upper()} = {command['name']!r}")
    out += ["", "", "COMMANDS: Dict[str, CommandSpec] = {"]
    for command in spec["commands"]:
        since = parse_version(command["since"]) if "since" in command else None
        out.append(f"    Command.{snake(command['name']).upper()}: CommandSpec(")
        out.append(f"        {command['name']!r}, {command['type']!r}, (")
        for parameter in command["parameters"]:
            out.append(f"            Parameter({parameter['name']!r}, {parameter.get('unit', '')!r}, "
                       f"{parameter.get('min')!r}, {parameter.get('max')!r}, "
                       f"{bool(parameter.get('nonzero'))!r}, {parameter['example']!r}),")
        out.append(f"        ), {checks_parameter_count(command)!r}, {since!r}),")
    out.append("}")

    errors = ([(error["python"], error["code"], error["description"]) for error in spec["pi_errors"]]
              + [(error["python"], error["code"], f"{error['cpp']}: {error['description']}")
                 for error in spec["errors"]])
    out += _py_enum("ErrorType", "Errors that may occur during operations. Codes above 100 come from the Pi "
                    "itself, the others from the mainboard (BarBotState_t)", errors)
    out += _py_enum("BoardType", "The extension boards, by I2C address",
                    [(board["name"], f"0x{board['address']:02X}", board["description"])
                     for board in spec["i2c"]["boards"]])
    out += _py_enum("LEDMode", "Modes of the mainboard LED strip (SetLED)",
                    [(mode["name"], mode["value"], None) for mode in spec["led_modes"]])
    out += _py_enum("PlatformLEDMode", "Modes of the platform LEDs (PlatformLED)",
                    [(mode["name"], mode["value"], None) for mode in spec["platform_led_modes"]])

    out += ["", "",
            "class VersionGates:",
            '    """supports_<command>_command properties for commands that older firmware lacks.',
            "",
            "    Mixed into Mainboard, which provides firmware_version.",
            '    """']
    gated = [command for command in spec["commands"] if "since" in command]
    for command in gated:
        version = parse_version(command["since"])
        out += ["",
                "    @property",
                f"    def supports_{snake(command['name'])}_command(self) -> bool:",
                f'        """Whether the mainboard knows {command["name"]} (firmware {command["since"]} and later)"""',
                "        version = self.firmware_version",
                "        return version is not None \\",
                f"            and (version.major, version.minor, version.patch) >= {version!r}"]
    if not gated:
        out.append("    pass")
    out.append("")
    return "\n".join(out)


# --- Markdown ---------------------------------------------------------------------

def _range_text(parameter: dict) -> str:
    """'1..399', '≥ 1', 'not 0' or 'any'"""
    minimum, maximum = parameter.get("min"), parameter.get("max")
    parts = []
    if minimum is not None and maximum is not None:
        parts.append(f"{minimum}..{maximum}")
    elif minimum is not None:
        parts.append(f"≥ {minimum}")
    elif maximum is not None:
        parts.append(f"≤ {maximum}")
    if parameter.get("nonzero"):
        parts.append("not 0")
    return ", ".join(parts) or "any"


def render_markdown(spec: dict) -> str:
    """protocol/PROTOCOL.md"""
    factors = spec["firmware_version"]
    out = ["# BarBot protocol",
           "",
           f"<!-- {DO_NOT_EDIT} -->",
           "",
           "The Raspberry Pi talks to the mainboard over Bluetooth serial in text lines.",
           "The mainboard talks to the extension boards over I2C. This page lists the",
           "values both sides share. The transcripts in `transcripts/` pin the exact",
           "exchange on the wire.",
           "",
           "## Lines",
           "",
           "- **Request:** `<Command> [p1] [p2]…`, ended by `\\r` or `.`. Parameters are whole numbers.",
           "- **Answers:** `ACK <cmd> [value]`, `NAK <cmd>`, `DONE <cmd>`, `ERROR <cmd> <code> <parameter>`.",
           "- **Heartbeat:** `STATUS IDLE` or `STATUS <running command>` after 300 ms without a line.",
           "- **Do** commands answer `ACK`, later `DONE` or `ERROR`. Only one runs at a time; while it",
           f"  runs, every line except `{spec['abort']}` is ignored. `{spec['abort']}` while nothing runs is answered with NAK.",
           "- **Set** commands answer `ACK` or `NAK`. **Get** commands answer `ACK <cmd> <value>`.",
           "- Until homing has finished, every line is ignored.",
           "",
           "## Commands",
           "",
           "Ranges are inclusive. A value outside them is answered with `NAK`.",
           "",
           "| Command | Type | Parameters | Since | Description |",
           "|---|---|---|---|---|"]
    for command in spec["commands"]:
        parameters = "<br>".join(
            f"`{parameter['name']}` {_range_text(parameter)}" + (f" {parameter['unit']}" if parameter.get("unit") else "")
            for parameter in command["parameters"]) or "none"
        if not checks_parameter_count(command):
            parameters += " (more are ignored)"
        description = command["description"].strip()
        if "result" in command:
            description += f" Value: {command['result']}."
        if "error_parameter" in command:
            description += f" `ERROR` parameter: {command['error_parameter']}."
        out.append(f"| `{command['name']}` | {command['type'].capitalize()} | {parameters} | "
                   f"{command.get('since', '')} | {description} |")
    out += ["",
            "## Error codes",
            "",
            "Sent by the mainboard in `ERROR <cmd> <code> <parameter>`. They are never renumbered.",
            "",
            "| Code | Firmware (`BarBotState_t`) | Python (`ErrorType`) | Meaning |",
            "|---|---|---|---|"]
    out += [f"| {error['code']} | `{error['cpp']}` | `{error['python']}` | {error['description']} |"
            for error in spec["errors"]]
    out += ["",
            "The Pi reports these itself; they never appear on the wire:",
            "",
            "| Code | Python (`ErrorType`) | Meaning |",
            "|---|---|---|"]
    out += [f"| {error['code']} | `{error['python']}` | {error['description']} |" for error in spec["pi_errors"]]
    for title, key, command in (("LED strip modes (`SetLED`)", "led_modes", "LED_TYPE_"),
                                ("Platform LED modes (`PlatformLED`)", "platform_led_modes", "BALANCE_LED_TYPE_")):
        out += ["", f"## {title}", "", "| Value | Name |", "|---|---|"]
        out += [f"| {mode['value']} | `{command}{mode['name']}` |" for mode in spec[key]]
    out += ["",
            "## Firmware version",
            "",
            spec["firmware_version"]["description"].strip(),
            f"The number is `major * {factors['major_factor']} + minor * {factors['minor_factor']} + patch`,",
            f"so `v4.7.0` is `{4 * factors['major_factor'] + 7 * factors['minor_factor']}`.",
            "",
            "## I2C (mainboard ↔ extension boards)",
            "",
            f"Every board answers the ping command ({spec['i2c']['ping_command']}) with its own address.",
            "",
            "| Board | Address | Command bytes | Error values |",
            "|---|---|---|---|"]
    for board in spec["i2c"]["boards"]:
        commands = ", ".join(f"`{name}` {value}" for name, value in board["commands"].items())
        errors = ", ".join(f"`{name}` {value}" for name, value in board.get("errors", {}).items())
        out.append(f"| {board['name'].capitalize()} | 0x{board['address']:02X} | {commands} | {errors} |")
    out.append("")
    return "\n".join(out)


# --- boundary transcript ------------------------------------------------------------

def boundary_values(parameter: dict) -> List[tuple]:
    """(label, value) just inside and just outside each limit"""
    values = []
    if parameter.get("min") is not None:
        values += [("min", parameter["min"]), ("below_min", parameter["min"] - 1)]
    if parameter.get("max") is not None:
        values += [("max", parameter["max"]), ("above_max", parameter["max"] + 1)]
    if parameter.get("nonzero"):
        values += [("minus_one", -1), ("zero", 0), ("one", 1)]
    return values


def boundary_cases(spec: dict) -> List[dict]:
    """For every limit of every parameter: one case just inside, one just outside"""
    cases = []
    for command in spec["commands"]:
        name = command["name"]
        for index, parameter in enumerate(command["parameters"]):
            for label, value in boundary_values(parameter):
                arguments = [other["example"] for other in command["parameters"]]
                arguments[index] = value
                line = " ".join([name] + [str(argument) for argument in arguments])
                accepted = accepts(parameter, value)
                case = {
                    "name": f"boundary_{snake(name)}_{parameter['name']}_{label}",
                    "description": f"{name} {parameter['name']} {value} is {'accepted' if accepted else 'refused'}"
                                   f" ({_range_text(parameter)})",
                    "boundary": "accepted" if accepted else "rejected",
                }
                if accepted:
                    case["firmware"] = {"outcome": "done"}
                    case["exchange"] = [{"pi": line}, {"board": f"ACK {name}"}]
                    if command["type"] == "do":
                        case["exchange"].append({"board": f"DONE {name}"})
                    error = "NONE"
                else:
                    case["exchange"] = [step for _ in range(PI_TRIES_ON_NAK)
                                        for step in ({"pi": line}, {"board": f"NAK {name}"})]
                    error = "NACK_RECEIVED"
                case["python"] = {"call": [command["type"], name] + arguments,
                                  "result": {"error": error, "return_parameters": []}}
                cases.append(case)
    return cases


def _yaml_scalar(value) -> str:
    if isinstance(value, bool) or value is None:
        raise SpecError(f"unexpected value {value!r} in a transcript")
    if isinstance(value, int):
        return str(value)
    text = str(value)
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_ .,()]*", text) and text not in ("NO", "YES", "ON", "OFF"):
        return text
    return "'" + text.replace("'", "''") + "'"


def _yaml_flow(mapping: dict) -> str:
    items = []
    for key, value in mapping.items():
        if isinstance(value, dict):
            items.append(f"{key}: {_yaml_flow(value)}")
        elif isinstance(value, list):
            items.append(f"{key}: [{', '.join(_yaml_scalar(item) for item in value)}]")
        else:
            items.append(f"{key}: {_yaml_scalar(value)}")
    return "{" + ", ".join(items) + "}"


def render_boundaries(spec: dict) -> str:
    """protocol/transcripts/boundaries.yaml, in the format of the hand-written transcripts"""
    out = [f"# {DO_NOT_EDIT}",
           "# Every parameter limit of the spec, just inside (accepted) and just outside",
           "# (refused, the Pi tries three times). Other parameters use their example value.",
           ]
    for case in boundary_cases(spec):
        out += ["",
                f"- name: {case['name']}",
                f"  description: {_yaml_scalar(case['description'])}",
                f"  boundary: {case['boundary']}"]
        if "firmware" in case:
            out.append(f"  firmware: {_yaml_flow(case['firmware'])}")
        out.append("  exchange:")
        out += [f"    - {key}: {_yaml_scalar(value)}" for step in case["exchange"] for key, value in step.items()]
        out.append("  python:")
        out.append(f"    call: [{', '.join(_yaml_scalar(item) for item in case['python']['call'])}]")
        out.append(f"    result: {_yaml_flow(case['python']['result'])}")
    out.append("")
    return "\n".join(out)


# --- main ---------------------------------------------------------------------------

def render_all(spec: dict) -> Dict[str, str]:
    """Every generated file: {path relative to the repository: content}"""
    return {
        CPP_HEADER: render_cpp(spec),
        PYTHON_MODULE: render_python(spec),
        MARKDOWN_PAGE: render_markdown(spec),
        BOUNDARY_TRANSCRIPT: render_boundaries(spec),
    }


def outdated_files(root: Path = REPO_ROOT, spec: Optional[dict] = None) -> List[str]:
    """The generated files whose content differs from what the spec gives"""
    spec = load_spec(root / "protocol" / "protocol.yaml") if spec is None else spec
    outdated = []
    for relative, content in render_all(spec).items():
        path = root / relative
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            outdated.append(relative)
    return outdated


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only check that the generated files are up to date")
    args = parser.parse_args(argv)
    try:
        spec = load_spec()
    except SpecError as error:
        print(f"protocol/protocol.yaml: {error}", file=sys.stderr)
        return 2
    if args.check:
        outdated = outdated_files(REPO_ROOT, spec)
        for relative in outdated:
            print(f"out of date: {relative}", file=sys.stderr)
        if outdated:
            print("Run `python protocol/generate.py` and commit the result.", file=sys.stderr)
            return 1
        print("Generated protocol files are up to date.")
        return 0
    for relative, content in render_all(spec).items():
        path = REPO_ROOT / relative
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8", newline="\n")
            print(f"wrote {relative}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
