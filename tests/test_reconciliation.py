import json
from datetime import date
from pathlib import Path

import duckdb
import pytest

from financial_dq.engine import ControlError, check_controls, reconcile

FIXTURES = Path(__file__).parent / "fixtures"
DAY = date(2026, 1, 15)


@pytest.fixture
def db():
    with duckdb.connect() as connection:
        yield connection


def test_manual_oracle(db):
    result = reconcile(db, DAY, FIXTURES / "source.csv", FIXTURES / "target.csv")
    expected = json.loads((FIXTURES / "expected.json").read_text())
    assert {k: result[k] for k in expected} == expected
    assert db.sql("""
        SELECT key_id, rule, delta_minor FROM exceptions ORDER BY key_id, rule
    """).fetchall() == [
        ("B", "AMOUNT_MISMATCH", -500),
        ("C", "SOURCE_ONLY", -2000),
        ("D", "COUNTERPART_EXCLUDED", None),
        ("D", "DUPLICATE_KEY", None),
        ("D", "DUPLICATE_KEY", None),
        ("F", "TARGET_ONLY", 2500),
    ]


def test_repaired(db):
    result = reconcile(db, DAY, FIXTURES / "source.csv", FIXTURES / "target_repaired.csv")
    assert result["status"] == "PASS"
    assert result["matched_keys"] == 5
    assert result["exception_keys"] == result["unkeyed_rows"] == 0
    assert db.sql("SELECT count(*) FROM exceptions").fetchone() == (0,)


@pytest.mark.parametrize(
    "damage",
    [
        "DELETE FROM quarantine WHERE side='source'",
        "UPDATE comparable SET amount = amount + 1 WHERE side='target'",
        "DELETE FROM comparison WHERE key_id='B'",
        "INSERT INTO comparison SELECT * FROM comparison WHERE key_id='A'",
    ],
)
def test_failed_control_is_processing_error(db, damage):
    reconcile(db, DAY, FIXTURES / "source.csv", FIXTURES / "target.csv")
    db.execute(damage)
    with pytest.raises(ControlError):
        check_controls(db)


@pytest.fixture
def run(db, tmp_path):
    def snapshots(source, target):
        paths = []
        for side, rows in (("source", source), ("target", target)):
            path = tmp_path / f"{side}.csv"
            path.write_text(
                "business_date,transaction_id,amount_minor,currency,status\n"
                + "\n".join(rows)
                + "\n",
                encoding="utf-8",
            )
            paths.append(path)
        return reconcile(db, DAY, *paths)

    return snapshots


def test_duplicates_before_validation(db, run):
    row = "2026-01-15,D,5,CAD,POSTED"
    result = run([row], [row, "2026-01-15,D,1.5,CAD,UNKNOWN"])
    assert result["exception_keys"] == 1
    assert result["compared_keys"] == 0
    assert result["unsummable_rows"] == {"source": 0, "target": 1}
    assert result["rule_hits"] == {
        "COUNTERPART_EXCLUDED": 1,
        "DUPLICATE_KEY": 2,
        "INVALID_AMOUNT": 1,
        "INVALID_STATUS": 1,
    }
    assert db.sql("SELECT count(*) FROM quarantine").fetchone() == (3,)


def test_unkeyed_only(run):
    result = run(["2026-01-15,,0,CAD,POSTED"], ["2026-01-15,  ,0,CAD,POSTED"])
    assert result["exception_keys"] == 0
    assert result["unkeyed_rows"] == 2
    assert result["unkeyed_rows_by_side"] == {"source": 1, "target": 1}
    assert result["status"] == "FAIL"


def test_currency_mismatch(db, run):
    result = run(["2026-01-15,A,10,CAD,POSTED"], ["2026-01-15,A,20,USD,REVERSED"])
    assert result["exception_keys"] == 1
    assert result["rule_hits"] == {"CURRENCY_MISMATCH": 1, "STATUS_MISMATCH": 1}
    assert db.sql("SELECT DISTINCT delta_minor FROM exceptions").fetchall() == [(None,)]
    assert result["totals_minor"]["USD"]["comparable"]["delta"] == 20
    assert result["totals_minor"]["CAD"]["comparable"]["delta"] == -10


@pytest.mark.parametrize("whitespace", ["\v", "\x85", "\u00a0\t"])
def test_whitespace_only_ids_are_unkeyed(db, run, whitespace):
    valid_id = f"{whitespace}A "
    rows = [f"2026-01-15,{key},1,CAD,POSTED" for key in (whitespace, valid_id)]
    result = run(rows, rows)
    assert result["status"] == "FAIL"
    assert result["rule_hits"] == {"INVALID_TRANSACTION_ID": 2}
    assert result["unkeyed_rows_by_side"] == {"source": 1, "target": 1}
    assert result["matched_keys"] == 1
    assert db.sql("SELECT key_id FROM comparison").fetchall() == [(valid_id,)]


@pytest.mark.parametrize(
    "row,rule,unkeyed,unsummable",
    [
        ("2026-01-14,X,10,CAD,POSTED", "INVALID_BUSINESS_DATE", 0, 0),
        ("2026-02-30,X,10,CAD,POSTED", "INVALID_BUSINESS_DATE", 1, 0),
        ("20260115,X,10,CAD,POSTED", "INVALID_BUSINESS_DATE", 1, 0),
        ("2026-01-15,X,10,EUR,POSTED", "INVALID_CURRENCY", 0, 1),
        ("2026-01-15,X,10,CAD,pending", "INVALID_STATUS", 0, 0),
        ("2026-01-15,X,10.00,CAD,POSTED", "INVALID_AMOUNT", 0, 1),
        ("2026-01-15,X,9223372036854775808,CAD,POSTED", "INVALID_AMOUNT", 0, 1),
    ],
)
def test_invalid_fields(run, row, rule, unkeyed, unsummable):
    clean = "2026-01-15,A,10,CAD,POSTED"
    result = run([clean, row], [clean])
    assert result["status"] == "FAIL"
    assert result["unkeyed_rows"] == unkeyed
    assert result["exception_keys"] == 1 - unkeyed
    assert result["unsummable_rows"]["source"] == unsummable
    assert result["rule_hits"] == {rule: 1}
    assert set(result["totals_minor"]) == {"CAD"}


def test_invalid_counterpart_excluded_without_duplicate(run):
    result = run(["2026-01-15,X,50,CAD,BAD"], ["2026-01-15,X,50,USD,POSTED"])
    assert result["compared_keys"] == 0
    assert result["quarantined_rows"] == {"source": 1, "target": 1}
    assert result["rule_hits"] == {"INVALID_STATUS": 1, "COUNTERPART_EXCLUDED": 1}


def test_offsetting_errors_do_not_pass(db, run):
    result = run(
        ["2026-01-15,01,100,CAD,POSTED", "2026-01-15,1,200,CAD,POSTED"],
        ["2026-01-15,01,200,CAD,POSTED", "2026-01-15,1,100,CAD,POSTED"],
    )
    assert result["totals_minor"]["CAD"]["comparable"]["delta"] == 0
    assert result["status"] == "FAIL"
    assert result["exception_keys"] == 2
    assert db.sql("SELECT key_id, delta_minor FROM exceptions ORDER BY key_id").fetchall() == [
        ("01", 100),
        ("1", -100),
    ]


def test_multiple_rules_count_one_key(run):
    result = run(["2026-01-15,X,-1,CAD,REVERSED"], ["2026-01-15,X,0,CAD,POSTED"])
    assert result["rule_hits"] == {"AMOUNT_MISMATCH": 1, "STATUS_MISMATCH": 1}
    assert result["exception_keys"] == result["mismatched_keys"] == 1
    assert result["totals_minor"]["CAD"]["raw"]["delta"] == 1


def test_no_cross_currency_netting(run):
    result = run(
        ["2026-01-15,A,0,USD,POSTED", "2026-01-15,B,0,CAD,POSTED"],
        ["2026-01-15,A,-100,USD,POSTED", "2026-01-15,B,100,CAD,POSTED"],
    )
    assert result["status"] == "FAIL"
    assert result["totals_minor"]["CAD"]["raw"]["delta"] == 100
    assert result["totals_minor"]["USD"]["raw"]["delta"] == -100


def test_wide_sum_and_delta(db, run):
    high = 2**63 - 1
    low = -(2**63)
    result = run(
        [f"2026-01-15,A,{low},CAD,POSTED", f"2026-01-15,B,{low},CAD,POSTED"],
        [f"2026-01-15,A,{high},CAD,POSTED", f"2026-01-15,B,{high},CAD,POSTED"],
    )
    raw = result["totals_minor"]["CAD"]["raw"]
    assert raw == {"source": low * 2, "target": high * 2, "delta": (high - low) * 2}
    assert db.sql("SELECT DISTINCT delta_minor FROM exceptions").fetchall() == [(high - low,)]
