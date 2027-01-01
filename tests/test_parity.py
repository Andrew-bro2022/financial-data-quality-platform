"""Compare the stage 4 baseline to both executions of the authoritative models."""

import csv
import json
from datetime import date
from pathlib import Path

import duckdb
import pytest

from financial_dq import audit, engine, reports, warehouse

DAY = date(2026, 1, 15)
FIXTURES = Path(__file__).parent / "fixtures"
CASES = [
    ("failed", "source", "target"),
    ("repaired", "source", "target_repaired"),
    ("mixed", "mixed_source", "mixed_target"),
]


def compare_baseline(db, case, controls, metrics):
    actual = {
        name: db.sql(query).fetchall()
        for name, query in {
            "classified": """select side,row_num,key_date,key_id,amount,unit,rules
                          from classified order by side,row_num""",
            "comparison": "select * from comparison order by key_date,key_id",
            "exceptions": "select * from exceptions order by all",
        }.items()
    }
    actual["controls"] = controls
    expected = json.loads((FIXTURES / f"baseline_{case}.json").read_text(encoding="utf-8"))
    actual["metrics"] = {k: metrics[k] for k in expected["metrics"]}
    assert json.loads(json.dumps(actual, default=str)) == expected


@pytest.mark.parametrize("case,source,target", CASES)
def test_in_memory(case, source, target):
    with duckdb.connect() as db:
        result = engine.reconcile(db, DAY, FIXTURES / f"{source}.csv", FIXTURES / f"{target}.csv")
        compare_baseline(db, case, result["controls"], result)


@pytest.mark.dbt
@pytest.mark.parametrize("case,source,target", CASES)
def test_dbt_parity(tmp_path, case, source, target):
    left, right = FIXTURES / f"{source}.csv", FIXTURES / f"{target}.csv"
    folder = warehouse.build(DAY, left, right, tmp_path)
    results = json.loads((folder / "target/run_results.json").read_text(encoding="utf-8"))
    assert all(n["status"] in ("success", "pass") for n in results["results"])
    assert any(n["unique_id"].startswith("test.") for n in results["results"])
    with duckdb.connect(str(folder / "warehouse.duckdb"), read_only=True) as db:
        controls = engine._records(db, "select * from controls order by side, currency")
        metrics = engine._records(db, "select * from metrics")[0]
        compare_baseline(db, case, controls, metrics)
        assert metrics["batch_status"] == ("PASS" if case == "repaired" else "FAIL")
        identity = audit.fingerprint(
            DAY,
            {
                "source": {"sha256": audit.checksum(left)},
                "target": {"sha256": audit.checksum(right)},
            },
            engine.RULE_VERSION,
            reports.PROCESSING_VERSION,
        )
        for name in warehouse.EXPORTS:
            path = folder / "power_bi" / f"{name}.csv"
            with path.open(encoding="utf-8", newline="") as stream:
                rows = list(csv.DictReader(stream))
            assert all(row["batch_id"] == identity for row in rows)
            assert len(rows) == db.sql(f"select count(*) from {name}").fetchone()[0]
        if case == "mixed":
            assert db.sql("""select delta_minor from bi_transactions
                             where transaction_id='D'""").fetchone()[0] == -(2**64 - 1)
