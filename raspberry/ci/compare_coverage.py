"""Compare two coverage.py JSON reports and fail when coverage dropped (B-022).

CI measures the PR and its base commit with the same settings
(`[tool.coverage]` in pyproject.toml) and runs:

    python ci/compare_coverage.py head.json --base base.json --summary "$GITHUB_STEP_SUMMARY"

The total (statements and branches together, as coverage.py reports it with
branch = true) must not be lower than on the base. Without a base report the
script only reports. It prints a Markdown table and appends it to --summary.
"""
import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

# coverage of the same code is deterministic, so this only absorbs float
# rounding; one line in a few thousand is still a drop
TOLERANCE_PERCENT = 0.005


@dataclass
class Totals:
    """The totals of one coverage report."""

    covered_lines: int
    num_statements: int
    covered_branches: int
    num_branches: int
    percent: float

    @property
    def line_percent(self) -> float:
        """Covered statements in percent."""
        return _percent(self.covered_lines, self.num_statements)

    @property
    def branch_percent(self) -> float:
        """Covered branches in percent."""
        return _percent(self.covered_branches, self.num_branches)


def _percent(covered: int, total: int) -> float:
    return 100.0 * covered / total if total else 100.0


def load_totals(path: Path) -> Totals:
    """Read the totals of a coverage.py JSON report."""
    totals = json.loads(Path(path).read_text(encoding="utf-8"))["totals"]
    return Totals(
        covered_lines=totals["covered_lines"],
        num_statements=totals["num_statements"],
        covered_branches=totals["covered_branches"],
        num_branches=totals["num_branches"],
        percent=totals["percent_covered"],
    )


def _row(name: str, head: float, base: float | None) -> str:
    if base is None:
        return f"| {name} | {head:.2f} % | | |"
    return f"| {name} | {head:.2f} % | {base:.2f} % | {head - base:+.2f} |"


def report(head: Totals, base: Totals | None, verdict: str) -> str:
    """Markdown table of the head (and base) coverage with a verdict line."""
    lines = [
        "### Python coverage",
        "",
        "| | This PR | Base | Change |",
        "|---|---|---|---|",
        _row("Total (statements + branches)", head.percent, base.percent if base else None),
        _row(f"Statements ({head.covered_lines}/{head.num_statements})",
             head.line_percent, base.line_percent if base else None),
        _row(f"Branches ({head.covered_branches}/{head.num_branches})",
             head.branch_percent, base.branch_percent if base else None),
        "",
        verdict,
        "",
    ]
    return "\n".join(lines)


def compare(head: Totals, base: Totals) -> tuple[bool, str]:
    """Whether the head keeps the base coverage, and the Markdown report."""
    passed = head.percent >= base.percent - TOLERANCE_PERCENT
    if passed:
        verdict = "Coverage did not drop."
    else:
        verdict = (f"**Coverage dropped** by {base.percent - head.percent:.2f} points. "
                   "Add tests for the new or changed code.")
    return passed, report(head, base, verdict)


def main(argv: list[str] | None = None) -> int:
    """Command line entry point, returns the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("head", type=Path, help="coverage JSON of this change")
    parser.add_argument("--base", type=Path, help="coverage JSON of the base commit")
    parser.add_argument("--summary", type=Path, help="Markdown file to append the report to")
    args = parser.parse_args(argv)

    head = load_totals(args.head)
    if args.base is None:
        passed, text = True, report(head, None, "No base to compare with.")
    elif not args.base.exists():
        passed, text = True, report(head, None, f"No base report ({args.base}), nothing compared.")
    else:
        passed, text = compare(head, load_totals(args.base))

    print(text)
    if args.summary is not None:
        with open(args.summary, "a", encoding="utf-8") as summary:
            summary.write(text)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
