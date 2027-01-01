"""Prevent broken links and drift between published synthetic evidence files."""

import csv
import json
import re
from datetime import date
from pathlib import Path
from urllib.parse import unquote

from financial_dq import ROOT, audit, benchmark

EXAMPLES = ROOT / "examples"


def load(path: str) -> dict:
    return json.loads((EXAMPLES / path).read_text(encoding="utf-8"))


def test_documentation_links():
    for page in [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", page.read_text(encoding="utf-8")):
            if link.startswith(("https://", "http://", "#")):
                continue
            target = (page.parent / unquote(link.split("#")[0])).resolve()
            assert target.is_relative_to(ROOT) and target.exists(), (page, link)


def test_curated_reports_and_power_bi_agree():
    failed = load("fail/summary.json")
    repaired = load("pass/summary.json")
    assert repaired["resolved_from"] == [failed["run_id"]]
    assert repaired["resolved_count"] == failed["open_count"] == 5
    for report in (failed, repaired):
        assert report["identity"] == audit.fingerprint(
            date.fromisoformat(report["business_date"]),
            report["inputs"],
            report["rule_version"],
            report["processing_version"],
        )
        for snapshot in report["inputs"].values():
            path = Path(snapshot["file"].replace("\\", "/"))
            assert not path.is_absolute()
            assert audit.checksum(ROOT / path) == snapshot["sha256"]
        folder = EXAMPLES / report["status"].lower()
        for name in ("report.html", "report.md"):
            assert report["run_id"] in (folder / name).read_text(encoding="utf-8")

    bi = EXAMPLES / "power_bi"
    with (bi / "bi_batch.csv").open(encoding="utf-8", newline="") as stream:
        (batch,) = csv.DictReader(stream)
    assert batch["batch_id"] == failed["identity"]
    assert batch["batch_status"] == failed["status"] == "FAIL"
    assert int(batch["exception_keys"]) == failed["exception_keys"]
    assert benchmark.findings(bi / "bi_findings.csv") == benchmark.findings(
        EXAMPLES / "fail" / "exceptions.csv"
    )


def test_measured_runs_agree_with_injection_log():
    original = load("benchmark/benchmark.json")
    clean = load("benchmark/clean-run.json")
    for run in (original, clean):
        assert all(value > 0 for value in run.pop("seconds").values())
        assert not any(run["differences"].values())
    assert original == clean
    hits = benchmark.findings(EXAMPLES / "benchmark" / "expected.csv")
    assert hits.total() == original["actual_hits"] == original["expected_hits"]
    assert sum(original["injected_cases"].values()) == len(
        load("benchmark/injections.json")["injections"]
    )
