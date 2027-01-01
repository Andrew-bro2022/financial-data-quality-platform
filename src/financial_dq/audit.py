"""Per-date metadata transactions. Analytical queries stay in DuckDB."""

import hashlib
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path

import duckdb

from . import ROOT, sql

RUNS = ROOT / "var" / "runs"


def _path(day: date, root: Path) -> Path:
    return root / "audit" / f"{day.isoformat()}.sqlite3"


@contextmanager
def writer(day: date, root: Path):
    path = _path(day, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=120)) as conn, conn:
        conn.executescript(sql("audit/schema.sql"))
        # Acquire the writer lock before cache lookup, including on the first run.
        conn.execute("BEGIN IMMEDIATE")
        yield conn


def fingerprint(day: date, inputs: dict, rules: str, processing: str) -> str:
    parts = [
        day.isoformat(),
        inputs["source"]["sha256"],
        inputs["target"]["sha256"],
        rules,
        processing,
    ]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def checksum(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def lookup(conn: sqlite3.Connection, identity: str, root: Path) -> dict | None:
    row = conn.execute(
        """
        SELECT run_id, manifest FROM attempts
        WHERE identity = ? AND attempt_id = run_id AND status IN ('PASS','FAIL')
    """,
        (identity,),
    ).fetchone()
    if not row:
        return None
    directory = root / row[0]
    for filename, digest in json.loads(row[1]).items():
        if checksum(directory / filename) != digest:
            raise ValueError(f"Report integrity check failed for {row[0]}/{filename}")
    return json.loads((directory / "summary.json").read_text(encoding="utf-8"))


def record(conn: sqlite3.Connection, attempt: dict, manifest: dict | None = None) -> None:
    conn.execute(
        """
        INSERT INTO attempts (attempt_id, run_id, identity, status, started_at, finished_at,
                              source, target, rule_version, processing_version, error, manifest)
        VALUES (:attempt_id, :run_id, :identity, :status, :started_at, :finished_at,
                :source, :target, :rule_version, :processing_version, :error, :manifest)
    """,
        {
            "error": None,
            "identity": None,
            **attempt,
            "manifest": json.dumps(manifest) if manifest else None,
        },
    )


def update_issues(conn: sqlite3.Connection, db: duckdb.DuckDBPyConnection, run_id: str) -> dict:
    # A repeated key can produce many evidence rows for one underlying rule.
    rows = db.execute("""
        SELECT DISTINCT rule, key_date, key_id,
            CASE WHEN target_row IS NULL THEN 'source'
                 WHEN source_row IS NULL THEN 'target' ELSE 'both' END AS side,
            CASE WHEN key_date IS NULL OR key_id IS NULL
                 THEN coalesce(source_row, target_row) END AS unkeyed_row
        FROM exceptions
    """).fetchall()
    current = {
        json.dumps([rule, str(day) if day else None, key, side, row])
        for rule, day, key, side, row in rows
    }
    active = dict(
        conn.execute("SELECT issue_key, first_run_id FROM issues WHERE resolved_run_id IS NULL")
    )
    opened = sorted(current - active.keys())
    resolved = sorted(active.keys() - current)
    conn.executemany("INSERT INTO issues VALUES (?, ?, NULL)", [(k, run_id) for k in opened])
    conn.executemany(
        """
        UPDATE issues SET resolved_run_id = ? WHERE issue_key = ? AND resolved_run_id IS NULL
    """,
        [(run_id, k) for k in resolved],
    )
    return {
        "opened_count": len(opened),
        "resolved_count": len(resolved),
        "open_count": len(current),
        "resolved_from": sorted({active[k] for k in resolved}),
    }


def episode_rows(conn: sqlite3.Connection, run_id: str) -> list:
    """Include open episodes and those closed in this revision."""
    rows = []
    for key, first, resolved in conn.execute(
        """
        SELECT issue_key, first_run_id, resolved_run_id FROM issues
        WHERE resolved_run_id IS NULL OR resolved_run_id = ? ORDER BY issue_key
    """,
        (run_id,),
    ):
        rule, day, transaction, side, number = json.loads(key)
        label = f"{transaction or '(empty)'}\n{day or '(invalid date)'}"
        rows.append(
            [label, rule, side if not number else f"{side} row {number}", first, resolved or "Open"]
        )
    return rows


def history(day: date, root: Path = RUNS) -> dict:
    path = _path(day, root)
    result = {"business_date": day.isoformat(), "last_pass": None, "attempts": [], "issues": []}
    if not path.exists():
        return result
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("BEGIN")
        last = conn.execute("SELECT run_id FROM last_pass").fetchone()
        result["last_pass"] = last[0] if last else None
        for row in conn.execute("SELECT * FROM attempts ORDER BY rowid"):
            attempt = dict(row)
            attempt.pop("manifest")
            result["attempts"].append(attempt)
        for row in conn.execute("SELECT * FROM issues ORDER BY rowid"):
            rule, day_key, key, side, number = json.loads(row["issue_key"])
            result["issues"].append(
                {
                    "rule": rule,
                    "key_date": day_key,
                    "transaction_id": key,
                    "side": side,
                    "unkeyed_row": number,
                    "first_run_id": row["first_run_id"],
                    "resolved_run_id": row["resolved_run_id"],
                }
            )
    return result
