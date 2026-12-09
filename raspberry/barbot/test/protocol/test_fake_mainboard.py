"""The fake mainboard answers like the firmware (B-032).

MainboardConnectionMockup takes the parameter counts and ranges from the
protocol spec. Here it plays every generated boundary case
(protocol/transcripts/boundaries.yaml), which the firmware replay runs too:
the same lines from the Pi must get the same result.
"""
import pytest

from barbot.logic.communication import Mainboard
from barbot.logic.communication.common import COMMANDS
from barbot.logic.communication.connection.mockup import InstantClock, MainboardConnectionMockup

from .transcripts import load_cases, sent_line

BOUNDARY_CASES = [case for case in load_cases() if case.get("boundary") and "python" in case]


def test_every_command_that_can_be_refused_has_boundary_cases():
    """The Get commands take no parameters and ignore extra ones"""
    covered = {case["python"]["call"][1] for case in BOUNDARY_CASES}
    can_be_refused = {name for name, spec in COMMANDS.items()
                      if spec.parameters or spec.checks_parameter_count}
    assert covered == can_be_refused | {"Home"}
    assert all(spec.type == "get" for name, spec in COMMANDS.items() if name not in covered)


@pytest.mark.parametrize("case", BOUNDARY_CASES, ids=lambda case: case["name"])
def test_the_fake_answers_like_the_firmware(case):
    fake = MainboardConnectionMockup(clock=InstantClock())
    method, *args = case["python"]["call"]
    result = getattr(Mainboard(fake), method)(*args)

    assert result.error.name == case["python"]["result"]["error"]
    expected_lines = [line for line in map(sent_line, case["exchange"]) if line is not None]
    assert fake.sent_lines == expected_lines
    refused = expected_lines if case["boundary"] == "rejected" else []
    assert fake.refused_lines == refused


@pytest.mark.parametrize("line, refused", [
    ("Draft 0 50", False),
    ("Draft 12 50", True),       # port out of range
    ("Draft 0", True),           # one parameter missing
    ("Straw 1", True),           # Straw takes none
    ("Home 1", False),           # Home doesn't check the count
    ("GetWeight 5", False),      # nor do the Get commands
    ("Move abc", False),         # atoi: 0 mm
    ("Crush abc", True),         # atoi: 0 g, below the minimum
    ("SetBalanceCalibration 0", True),
], ids=lambda value: str(value))
def test_the_fake_refuses_what_the_firmware_refuses(line, refused):
    fake = MainboardConnectionMockup(clock=InstantClock())
    fake.send(line)
    answer = fake.read_line()
    command = line.split()[0]
    assert (answer == f"NAK {command}") == refused
    assert fake.refused_lines == ([line] if refused else [])


def test_a_script_wins_over_the_refusal():
    """tests script answers for lines the firmware would refuse, e.g. a late ACK"""
    fake = MainboardConnectionMockup(clock=InstantClock())
    fake.script("Draft", "ACK Draft", "DONE Draft")
    fake.send("Draft 12 50")
    assert fake.read_line() == "ACK Draft"
    assert fake.refused_lines == []
