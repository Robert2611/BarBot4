# pylint: disable=missing-module-docstring, missing-function-docstring
"""Tests for raspberry/ci/compare_coverage.py, the coverage gate in CI (B-022)."""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "ci" / "compare_coverage.py"
_spec = importlib.util.spec_from_file_location("compare_coverage", SCRIPT)
compare_coverage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(compare_coverage)


def write_report(path: Path, covered_lines, statements, covered_branches, branches) -> Path:
    """A coverage.py JSON report with only the totals the script reads."""
    covered = covered_lines + covered_branches
    total = statements + branches
    path.write_text(json.dumps({"totals": {
        "covered_lines": covered_lines,
        "num_statements": statements,
        "covered_branches": covered_branches,
        "num_branches": branches,
        "percent_covered": 100.0 * covered / total,
    }}))
    return path


def test_reads_the_totals(tmp_path):
    totals = compare_coverage.load_totals(write_report(tmp_path / "c.json", 75, 100, 30, 50))
    assert totals.percent == pytest.approx(70.0)
    assert totals.line_percent == pytest.approx(75.0)
    assert totals.branch_percent == pytest.approx(60.0)


def test_no_branches_counts_as_fully_covered(tmp_path):
    totals = compare_coverage.load_totals(write_report(tmp_path / "c.json", 5, 10, 0, 0))
    assert totals.branch_percent == pytest.approx(100.0)


@pytest.mark.parametrize("head, ok", [
    ((80, 100, 40, 50), True),   # better
    ((75, 100, 30, 50), True),   # same
    ((76, 101, 30, 50), True),   # new code fully covered
    ((74, 100, 30, 50), False),  # one line less covered
    ((75, 100, 29, 50), False),  # one branch less covered
    ((75, 101, 30, 50), False),  # new code not covered
])
def test_fails_only_when_coverage_drops(tmp_path, head, ok):
    base = compare_coverage.load_totals(write_report(tmp_path / "base.json", 75, 100, 30, 50))
    head = compare_coverage.load_totals(write_report(tmp_path / "head.json", *head))
    passed, _ = compare_coverage.compare(head, base)
    assert passed is ok


def test_report_shows_both_and_the_change(tmp_path):
    base = compare_coverage.load_totals(write_report(tmp_path / "base.json", 75, 100, 30, 50))
    head = compare_coverage.load_totals(write_report(tmp_path / "head.json", 74, 100, 30, 50))
    passed, report = compare_coverage.compare(head, base)
    assert not passed
    assert "70.00 %" in report  # base
    assert "69.33 %" in report  # head
    assert "-0.67" in report
    assert "60.00 %" in report  # branch coverage
    assert "dropped" in report.lower()


def test_main_fails_on_a_drop_and_writes_the_summary(tmp_path, capsys):
    base = write_report(tmp_path / "base.json", 75, 100, 30, 50)
    head = write_report(tmp_path / "head.json", 70, 100, 30, 50)
    summary = tmp_path / "summary.md"
    summary.write_text("earlier step\n")
    code = compare_coverage.main([str(head), "--base", str(base), "--summary", str(summary)])
    assert code == 1
    text = summary.read_text()
    assert text.startswith("earlier step\n")  # appended, as GITHUB_STEP_SUMMARY needs
    assert "dropped" in text.lower()
    assert "dropped" in capsys.readouterr().out.lower()


def test_main_passes_without_a_drop(tmp_path):
    base = write_report(tmp_path / "base.json", 75, 100, 30, 50)
    head = write_report(tmp_path / "head.json", 75, 100, 30, 50)
    assert compare_coverage.main([str(head), "--base", str(base)]) == 0


def test_main_without_base_only_reports(tmp_path, capsys):
    # pushes to master have nothing to compare with
    head = write_report(tmp_path / "head.json", 75, 100, 30, 50)
    assert compare_coverage.main([str(head)]) == 0
    assert "70.00 %" in capsys.readouterr().out


def test_main_with_a_missing_base_report_only_reports(tmp_path, capsys):
    # the base run failed to produce a report: don't block, but say so
    head = write_report(tmp_path / "head.json", 75, 100, 30, 50)
    assert compare_coverage.main([str(head), "--base", str(tmp_path / "missing.json")]) == 0
    assert "no base" in capsys.readouterr().out.lower()
