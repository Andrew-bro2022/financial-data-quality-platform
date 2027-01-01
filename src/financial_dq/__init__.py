"""Local reconciliation for synthetic transaction snapshots."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def sql(path: str) -> str:
    return (ROOT / "sql" / path).read_text(encoding="utf-8")
