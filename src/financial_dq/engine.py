"""Execute one business date in an isolated DuckDB connection."""

from datetime import date
from pathlib import Path

import duckdb

from . import models
from .inputs import Snapshot, load_inputs

RULE_VERSION = "1"
SIDES = ("source", "target")
POPULATIONS = ("raw", "comparable", "quarantined")


class ControlError(RuntimeError):
    """A processing invariant failed, so no business decision is valid."""


def _records(db: duckdb.DuckDBPyConnection, query: str) -> list[dict]:
    cursor = db.execute(query)
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def check_controls(db: duckdb.DuckDBPyConnection) -> list[dict]:
    controls = _records(db, models.statement("reporting/controls"))
    for row in controls:
        if not row["balanced"]:
            raise ControlError(f"Unbalanced control: {row}")
    coverage = _records(db, models.statement("reporting/coverage"))[0]
    if not all(coverage.values()):
        raise ControlError(f"Incomplete or duplicated comparison: {coverage}")
    return controls


def _totals(controls: list[dict]) -> dict:
    totals = {}
    for row in controls:
        if row["currency"] is None:
            continue
        units = totals.setdefault(row["currency"], {})
        for name in POPULATIONS:
            amounts = units.setdefault(name, {"source": 0, "target": 0})
            amounts[row["side"]] = row[f"{name}_minor"]
            amounts["delta"] = amounts["target"] - amounts["source"]
    return totals


def reconcile(
    db: duckdb.DuckDBPyConnection, day: date, source: Path | Snapshot, target: Path | Snapshot
) -> dict:
    inputs = load_inputs(db, source, target)
    models.context(db, day, "local")
    models.materialize(db)
    controls = check_controls(db)
    metrics = _records(db, models.statement("reporting/metrics"))[0]
    counts = {
        field: {side: sum(r[field] for r in controls if r["side"] == side) for side in SIDES}
        for field in ("raw_rows", "comparable_rows", "quarantined_rows", "unsummable_rows")
    }
    unkeyed = dict.fromkeys(SIDES, 0)
    unkeyed.update(
        db.execute("SELECT side, count(*) FROM quarantine WHERE NOT keyed GROUP BY side").fetchall()
    )
    hits = db.execute("SELECT rule, count(*) FROM exceptions GROUP BY rule ORDER BY rule")
    return {
        "business_date": day.isoformat(),
        "rule_version": RULE_VERSION,
        "inputs": inputs,
        "status": metrics.pop("batch_status"),
        **metrics,
        **counts,
        "unkeyed_rows_by_side": unkeyed,
        "rule_hits": dict(hits.fetchall()),
        "controls": controls,
        "totals_minor": _totals(controls),
    }
