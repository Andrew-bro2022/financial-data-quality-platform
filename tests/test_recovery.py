import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from financial_dq import reports
from financial_dq.audit import history

DAY = date(2026, 1, 15)
FIXTURES = Path(__file__).parent / "fixtures"
SOURCE = FIXTURES / "source.csv"
BAD = FIXTURES / "target.csv"
REPAIRED = FIXTURES / "target_repaired.csv"


def test_recovery_sequence(tmp_path, monkeypatch):
    # A different byte stream provides an earlier valid baseline.
    baseline = tmp_path / "baseline.csv"
    header, *body = SOURCE.read_text().splitlines()
    baseline.write_text("\n".join([header, *reversed(body)]), encoding="utf-8")

    def run(target):
        return reports.run_batch(DAY, SOURCE, target, tmp_path)

    first = run(baseline)
    assert first["status"] == "PASS"
    failed = run(BAD)
    assert failed["status"] == "FAIL"
    old = tmp_path / failed["run_id"] / "exceptions.csv"
    evidence = old.read_bytes()

    def disk_error(*args):
        raise OSError("simulated write failure")

    with monkeypatch.context() as patch:
        patch.setattr(reports, "_write_csv", disk_error)
        error = run(REPAIRED)
    assert error["status"] == "ERROR"
    assert "simulated write failure" in error["error"]
    state = history(DAY, tmp_path)
    assert state["last_pass"] == first["run_id"]
    assert len(state["issues"]) == 5
    assert all(issue["resolved_run_id"] is None for issue in state["issues"])
    repaired = run(REPAIRED)
    assert repaired["status"] == "PASS"
    assert repaired["identity"] == error["identity"]
    assert repaired["run_id"] != error["run_id"]
    assert repaired["resolved_count"] == 5
    for target, original in [(REPAIRED, repaired), (BAD, failed), (baseline, first)]:
        replay = run(target)
        assert replay["run_id"] == original["run_id"]
        assert replay["attempt_id"] != original["attempt_id"]
    state = history(DAY, tmp_path)
    assert state["last_pass"] == repaired["run_id"]
    assert [a["status"] for a in state["attempts"]] == [
        "PASS",
        "FAIL",
        "ERROR",
        "PASS",
        "PASS",
        "FAIL",
        "PASS",
    ]
    assert len({a["attempt_id"] for a in state["attempts"]}) == 7
    assert len(state["issues"]) == 5
    assert all(issue["first_run_id"] == failed["run_id"] for issue in state["issues"])
    assert all(issue["resolved_run_id"] == repaired["run_id"] for issue in state["issues"])
    assert old.read_bytes() == evidence
    assert len(list(tmp_path.glob("*/summary.json"))) == 4


def test_concurrent_same_day(tmp_path):
    def execute(_):
        return reports.run_batch(DAY, SOURCE, BAD, tmp_path)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(execute, range(4)))
    assert {r["status"] for r in results} == {"FAIL"}
    assert len({r["run_id"] for r in results}) == 1
    assert len({r["attempt_id"] for r in results}) == 4
    assert len(history(DAY, tmp_path)["issues"]) == 5


def test_changed_content_and_versions(tmp_path, monkeypatch):
    copy = tmp_path / "copy.csv"
    copy.write_bytes(BAD.read_bytes())
    initial = reports.run_batch(DAY, SOURCE, BAD, tmp_path)
    same = reports.run_batch(DAY, SOURCE, copy, tmp_path)
    assert initial["run_id"] == same["run_id"]
    copy.write_bytes(copy.read_bytes().replace(b"4500", b"5000"))
    revision = reports.run_batch(DAY, SOURCE, copy, tmp_path)
    assert revision["resolved_count"] == 1
    assert revision["opened_count"] == 0
    monkeypatch.setattr(reports, "PROCESSING_VERSION", "new")
    upgrade = reports.run_batch(DAY, SOURCE, copy, tmp_path)
    assert upgrade["identity"] != revision["identity"]
    assert upgrade["opened_count"] == 0
    assert len(history(DAY, tmp_path)["issues"]) == 5


def test_invalid_staging(tmp_path, monkeypatch):
    original = reports._write_csv

    def truncate(db, directory, name):
        original(db, directory, name)
        (directory / f"{name}.csv").write_bytes(b"")

    monkeypatch.setattr(reports, "_write_csv", truncate)
    result = reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)
    assert result["status"] == "ERROR"
    assert history(DAY, tmp_path)["last_pass"] is None
    assert json.loads((tmp_path / result["run_id"] / "summary.json").read_text()) == result


def test_reports_escape_fields_and_preserve_lineage(tmp_path):
    source = tmp_path / "one & two.csv"
    source.write_text(
        "business_date,transaction_id,amount_minor,currency,status\n"
        "2026-01-15,</td><script>alert(1)</script>|[x](url),-1,CAD,REVERSED\n",
        encoding="utf-8",
    )
    result = reports.run_batch(DAY, source, REPAIRED, tmp_path)
    folder = tmp_path / result["run_id"]
    html = (folder / "report.html").read_text(encoding="utf-8")
    md = (folder / "report.md").read_text(encoding="utf-8")
    assert "<script>alert" not in html + md
    assert "&lt;script&gt;" in html and "one &amp; two.csv" in html
    assert "|[x](url)" not in md
    assert 'value="SOURCE_ONLY"' in html
    assert "row 1" in html and "CAD 0.01" in html
    assert "row 1" in md and "CAD 0.01" in md
    assert "<script src" not in html and "https://" not in html


def test_modified_artifact_blocks_reuse(tmp_path):
    first = reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)
    path = tmp_path / first["run_id"] / "report.html"
    original = path.read_bytes()
    path.write_bytes(b"truncated")
    retry = reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)
    assert retry["status"] == "ERROR"
    assert "integrity check failed" in retry["error"]
    assert path.read_bytes() == b"truncated"
    path.write_bytes(original)
    assert reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)["run_id"] == first["run_id"]


def test_unkeyed_episodes_are_distinct(tmp_path):
    target = tmp_path / "unknown.csv"
    target.write_bytes(SOURCE.read_bytes() + b"2026-01-15,,4,CAD,POSTED\n" * 2)
    first = reports.run_batch(DAY, SOURCE, target, tmp_path)
    assert first["open_count"] == 2
    assert first["exception_keys"] == 0
    repaired = reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)
    assert repaired["resolved_count"] == 2
    issues = history(DAY, tmp_path)["issues"]
    assert {issue["unkeyed_row"] for issue in issues} == {6, 7}
    assert {issue["side"] for issue in issues} == {"target"}


def test_rule_version_and_day_change_identity(tmp_path, monkeypatch):
    first = reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)
    monkeypatch.setattr(reports.engine, "RULE_VERSION", "test-upgrade")
    revised = reports.run_batch(DAY, SOURCE, REPAIRED, tmp_path)
    other = date(2026, 1, 16)
    mismatch = reports.run_batch(other, SOURCE, REPAIRED, tmp_path)
    assert len({first["identity"], revised["identity"], mismatch["identity"]}) == 3
    assert history(DAY, tmp_path)["last_pass"] == revised["run_id"]
    assert history(other, tmp_path)["last_pass"] is None


def test_failed_rename_rolls_back_issues(tmp_path, monkeypatch):
    original = Path.rename

    def fail_stage(path, target):
        if path.name.startswith(".stage-"):
            raise PermissionError("simulated rename failure")
        return original(path, target)

    monkeypatch.setattr(Path, "rename", fail_stage)
    result = reports.run_batch(DAY, SOURCE, BAD, tmp_path)
    assert result["status"] == "ERROR"
    state = history(DAY, tmp_path)
    assert state["issues"] == []
    assert len(state["attempts"]) == 1
    assert not list(tmp_path.glob(".stage-*"))
    assert not list(tmp_path.glob("*/exceptions.csv"))


def test_equal_row_count_with_wrong_amount_blocks_publication(tmp_path, monkeypatch):
    original = reports._write_csv

    def corrupt(db, directory, name):
        original(db, directory, name)
        if name == "exceptions":
            path = directory / "exceptions.csv"
            path.write_bytes(path.read_bytes().replace(b",4500,", b",4499,"))

    monkeypatch.setattr(reports, "_write_csv", corrupt)
    result = reports.run_batch(DAY, SOURCE, BAD, tmp_path)
    assert result["status"] == "ERROR"
    assert "Invalid staged exceptions record" in result["error"]
    assert history(DAY, tmp_path)["issues"] == []


def test_reread_is_not_required_for_processing(tmp_path, monkeypatch):
    copy = tmp_path / "copy.csv"
    copy.write_bytes(BAD.read_bytes())
    original = reports.audit.lookup

    def replace_after_fingerprint(*args):
        copy.write_bytes(REPAIRED.read_bytes())
        return original(*args)

    monkeypatch.setattr(reports.audit, "lookup", replace_after_fingerprint)
    before = reports.run_batch(DAY, SOURCE, copy, tmp_path)
    after = reports.run_batch(DAY, SOURCE, copy, tmp_path)
    assert before["status"] == "FAIL"
    assert after["status"] == "PASS"
    assert before["identity"] != after["identity"]
    assert after["resolved_from"] == [before["run_id"]]
