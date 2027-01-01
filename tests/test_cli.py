import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from financial_dq import ROOT

FIXTURES = "tests/fixtures/"


def invoke(root, *args):
    return subprocess.run(
        [sys.executable, "run.py", "--run-root", str(root), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def command(root, target):
    return invoke(
        root,
        "reconcile",
        "--date",
        "2026-01-15",
        "--source",
        FIXTURES + "source.csv",
        "--target",
        FIXTURES + target,
    )


def report(line):
    directory = ROOT / line.split(" | ")[-1]
    return directory, json.loads((directory / "summary.json").read_text(encoding="utf-8"))


def read_rows(directory, name):
    with (directory / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.mark.parametrize(
    "target,code,status",
    [("target.csv", 1, "FAIL"), ("target_repaired.csv", 0, "PASS"), ("missing.csv", 2, "ERROR")],
)
def test_cli(tmp_path, target, code, status):
    process = command(tmp_path, target)
    assert process.returncode == code, process.stderr
    folder, summary = report(process.stdout.strip())
    assert summary["status"] == status
    assert summary["run_id"] == folder.name
    if code == 2:
        assert "target snapshot" in summary["error"]
        assert not (folder / "exceptions.csv").exists()
        return
    assert (
        summary["inputs"]["target"]["sha256"]
        == hashlib.sha256((ROOT / FIXTURES / target).read_bytes()).hexdigest()
    )
    errors = read_rows(folder, "exceptions.csv")
    quarantine = read_rows(folder, "quarantine.csv")
    if code == 0:
        assert errors == quarantine == []
        return
    assert len(errors) == 6
    assert len(quarantine) == 3
    mismatch = next(row for row in errors if row["rule"] == "AMOUNT_MISMATCH")
    assert mismatch["source_amount_minor"] == "5000"
    assert mismatch["target_amount_minor"] == "4500"
    assert mismatch["delta_minor"] == "-500"
    assert mismatch["source_row"] == mismatch["target_row"] == "2"
    assert Path(mismatch["target_file"]).name == "target.csv"
    assert [(r["side"], r["row_num"], r["rules"]) for r in quarantine] == [
        ("source", "4", "COUNTERPART_EXCLUDED"),
        ("target", "3", "DUPLICATE_KEY"),
        ("target", "4", "DUPLICATE_KEY"),
    ]


def test_demo(tmp_path):
    process = invoke(tmp_path, "demo")
    assert process.returncode == 0, process.stderr
    first, second = map(report, process.stdout.strip().splitlines())
    assert first[1]["status"] == "FAIL"
    assert second[1]["status"] == "PASS"
    assert first[0] != second[0]
    replay = invoke(tmp_path, "demo")
    assert replay.returncode == 0
    assert replay.stdout.count("replay attempt=") == 2
    state = json.loads(invoke(tmp_path, "history", "--date", "2026-01-15").stdout)
    assert state["last_pass"] == second[0].name
    assert len(state["attempts"]) == 4
    assert len(state["issues"]) == 5


def test_invalid_utf8_preserves_last_pass(tmp_path):
    run_root = tmp_path / "runs"
    source = ROOT / FIXTURES / "source.csv"
    target = tmp_path / "target.csv"
    valid_bytes = source.read_bytes()
    target.write_bytes(valid_bytes)
    args = ("reconcile", "--date", "2026-01-15", "--source", str(source), "--target", str(target))

    baseline = invoke(run_root, *args)
    assert baseline.returncode == 0, baseline.stderr
    published, baseline_summary = report(baseline.stdout.strip())
    assert baseline_summary["status"] == "PASS"
    summary_path = published / "summary.json"
    original_summary = summary_path.read_bytes()

    target.write_bytes(valid_bytes + b"\xff")
    invalid = invoke(run_root, *args)
    assert invalid.returncode == 2, invalid.stderr
    assert "target snapshot" in invalid.stderr
    assert "utf-8" in invalid.stderr
    _, error_summary = report(invalid.stdout.strip())
    assert error_summary["status"] == "ERROR"

    history = invoke(run_root, "history", "--date", "2026-01-15")
    assert history.returncode == 0, history.stderr
    ledger = json.loads(history.stdout)
    assert ledger["last_pass"] == baseline_summary["run_id"]
    assert [attempt["status"] for attempt in ledger["attempts"]] == ["PASS", "ERROR"]
    recorded_error = ledger["attempts"][-1]
    assert recorded_error["run_id"] == error_summary["run_id"]
    assert recorded_error["error"] == error_summary["error"]
    assert summary_path.read_bytes() == original_summary


def test_bad_request_date(tmp_path):
    process = invoke(tmp_path, "reconcile", "--date", "20260115", "--source", "s", "--target", "t")
    assert process.returncode == 2
    assert "YYYY-MM-DD" in process.stderr


def test_demo_rejects_unexpected_result(monkeypatch, capsys):
    from financial_dq import cli

    monkeypatch.setattr(
        cli,
        "run_batch",
        lambda *_: {
            "status": "ERROR",
            "error": "simulated error",
            "business_date": "2026-01-15",
            "run_id": "simulated",
        },
    )
    assert cli.demo() == 2
    assert "verification failed" in capsys.readouterr().err


def test_money_precision():
    from financial_dq.cli import money

    assert money(-1) == "-0.01"
    assert money(0) == "0.00"
    assert money(2**64 - 1) == "184467440737095516.15"


def test_control_error_does_not_publish_business_result(tmp_path, monkeypatch):
    from datetime import date

    from financial_dq import engine, reports

    def fail_controls(db):
        raise engine.ControlError("simulated imbalance")

    monkeypatch.setattr(engine, "check_controls", fail_controls)
    path = ROOT / FIXTURES / "source.csv"
    summary = reports.run_batch(date(2026, 1, 15), path, path, root=tmp_path)
    assert summary["status"] == "ERROR"
    assert summary["error"] == "ControlError: simulated imbalance"
    assert [f.name for f in (tmp_path / summary["run_id"]).iterdir()] == ["summary.json"]
