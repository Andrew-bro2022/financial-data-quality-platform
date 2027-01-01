"""Prepare immutable diagnostics and register them in the daily ledger."""

import csv
import json
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import duckdb

from . import audit, engine, models, sql
from .inputs import Snapshot
from .presentation import render

PROCESSING_VERSION = "0.3.0"


def _export(name: str) -> str:
    if name == "exceptions":
        return models.statement("reporting/exception_evidence")
    return sql("reporting/quarantine.sql")


def _write_csv(db: duckdb.DuckDBPyConnection, directory: Path, name: str) -> None:
    cursor = db.execute(_export(name))
    with (directory / f"{name}.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(col[0] for col in cursor.description)
        while batch := cursor.fetchmany(4096):
            writer.writerows(batch)


def _summary(directory: Path, result: dict) -> None:
    path = directory / "summary.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if json.loads(path.read_text(encoding="utf-8")) != result:
        raise ValueError("Summary validation failed")


def _validate_csv(db: duckdb.DuckDBPyConnection, directory: Path, result: dict) -> None:
    """Round-trip values against the ordered SQL exports before rendering."""
    expected = {
        "exceptions": sum(result["rule_hits"].values()),
        "quarantine": sum(result["quarantined_rows"].values()),
    }
    for name, count in expected.items():
        cursor = db.execute(_export(name))
        with (directory / f"{name}.csv").open(encoding="utf-8", newline="") as stream:
            reader = csv.reader(stream, strict=True)
            if next(reader, []) != [item[0] for item in cursor.description]:
                raise ValueError(f"Invalid staged {name} header")
            seen = 0
            while batch := cursor.fetchmany(4096):
                for record in batch:
                    seen += 1
                    if next(reader, None) != ["" if v is None else str(v) for v in record]:
                        raise ValueError(f"Invalid staged {name} record {seen}")
            if seen != count or next(reader, None) is not None:
                raise ValueError(f"Invalid staged {name} count")


def _manifest(directory: Path, result: dict) -> dict:
    for name in ("report.md", "report.html"):
        if result["run_id"] not in (directory / name).read_text(encoding="utf-8"):
            raise ValueError(f"Invalid staged {name}")
    return {path.name: audit.checksum(path) for path in directory.iterdir()}


def run_batch(day: date, source: Path, target: Path, root: Path = audit.RUNS) -> dict:
    started = datetime.now(UTC)
    run_id = f"{started:%Y%m%dT%H%M%S%fZ}-{uuid4().hex[:8]}"
    attempt = {
        "attempt_id": run_id,
        "run_id": run_id,
        "started_at": started.isoformat(),
        "business_date": day.isoformat(),
        "source": str(source),
        "target": str(target),
        "rule_version": engine.RULE_VERSION,
        "processing_version": PROCESSING_VERSION,
    }
    with audit.writer(day, root) as conn:
        conn.execute("SAVEPOINT publication")
        try:
            left = Snapshot.read("source", source)
            right = Snapshot.read("target", target)
            attempt["inputs"] = {"source": left.metadata(), "target": right.metadata()}
            attempt["identity"] = audit.fingerprint(
                day, attempt["inputs"], engine.RULE_VERSION, PROCESSING_VERSION
            )
            cached = audit.lookup(conn, attempt["identity"], root)
            if cached:
                audit.record(
                    conn,
                    {
                        **attempt,
                        "status": cached["status"],
                        "run_id": cached["run_id"],
                        "finished_at": datetime.now(UTC).isoformat(),
                    },
                )
                return {**cached, "attempt_id": run_id}

            with TemporaryDirectory(dir=root, prefix=".stage-") as temp:
                stage = Path(temp)
                with duckdb.connect() as db:
                    result = {**attempt, **engine.reconcile(db, day, left, right)}
                    result.update(audit.update_issues(conn, db, run_id))
                    _write_csv(db, stage, "exceptions")
                    _write_csv(db, stage, "quarantine")
                    _validate_csv(db, stage, result)
                result["finished_at"] = datetime.now(UTC).isoformat()
                render(stage, result, audit.episode_rows(conn, run_id))
                _summary(stage, result)
                manifest = _manifest(stage, result)
                audit.record(conn, result, manifest)
                # A reader can see the committed pointer only after the rename succeeds.
                stage.rename(root / run_id)
                return result
        except Exception as exc:
            conn.execute("ROLLBACK TO publication")
            error = {
                **attempt,
                "status": "ERROR",
                "finished_at": datetime.now(UTC).isoformat(),
                "error": f"{type(exc).__name__}: {exc}",
            }
            try:
                with TemporaryDirectory(dir=root, prefix=".error-") as temp:
                    _summary(Path(temp), error)
                    Path(temp).rename(root / run_id)
            except OSError as write_error:
                error["error"] += f" | Cannot persist diagnostics: {write_error}"
            audit.record(conn, error)
            return error
