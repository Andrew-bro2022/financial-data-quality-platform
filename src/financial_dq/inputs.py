"""Validate snapshot structure and preserve the original fields for diagnostics."""

import csv
import hashlib
import io
import json
from dataclasses import dataclass
from pathlib import Path

import duckdb

from . import sql

FIELDS = ("business_date", "transaction_id", "amount_minor", "currency", "status")


class InputError(ValueError):
    """A snapshot cannot be trusted as a complete file."""


@dataclass(frozen=True)
class Snapshot:
    path: Path
    data: bytes
    digest: str

    @classmethod
    def read(cls, side: str, path: Path) -> "Snapshot":
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise InputError(f"{side} snapshot {path}: {exc}") from exc
        return cls(path, data, hashlib.sha256(data).hexdigest())

    def metadata(self) -> dict:
        return {"file": str(self.path), "sha256": self.digest}


def _load(db: duckdb.DuckDBPyConnection, side: str, snapshot: Snapshot) -> None:
    stream = io.StringIO(snapshot.data.decode("utf-8-sig"), newline="")
    reader = csv.reader(stream, strict=True)
    header = next(reader, [])
    if len(header) != len(set(header)) or not set(FIELDS).issubset(header):
        raise ValueError(f"expected unique columns including {', '.join(FIELDS)}")
    positions = [header.index(field) for field in FIELDS]
    insert = sql("staging/insert.sql")
    batch: list[list[str]] = []

    def flush(offset: int) -> None:
        # Bind one JSON value to avoid expensive nested-list type inference.
        db.execute(
            insert, [side, str(snapshot.path), offset, json.dumps(batch, ensure_ascii=False)]
        )
        batch.clear()

    count = 0
    for count, row in enumerate(reader, start=1):
        if len(row) != len(header):
            raise ValueError(f"wrong column count at data row {count}")
        batch.append([row[i] for i in positions])
        if len(batch) == 10000:
            flush(count - len(batch))
    if not count:
        raise ValueError("header without data")
    if batch:
        flush(count - len(batch))


def load_inputs(
    db: duckdb.DuckDBPyConnection, source: Path | Snapshot, target: Path | Snapshot
) -> dict:
    db.execute(sql("staging/raw.sql"))
    inputs = {}
    for side, item in (("source", source), ("target", target)):
        snapshot = Snapshot.read(side, item) if isinstance(item, Path) else item
        try:
            _load(db, side, snapshot)
        except (ValueError, csv.Error) as exc:
            raise InputError(f"{side} snapshot {snapshot.path}: {exc}") from exc
        inputs[side] = snapshot.metadata()
    return inputs
