"""Command-line interface for the local portfolio demo."""

import argparse
import json
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb

from . import ROOT, audit, benchmark, warehouse
from .presentation import money
from .reports import run_batch

EXIT = {"PASS": 0, "FAIL": 1, "ERROR": 2}


def parse_day(value: str) -> date:
    try:
        day = date.fromisoformat(value)
        if day.isoformat() == value:
            return day
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a valid date in YYYY-MM-DD format")


def display(result: dict, root: Path) -> None:
    fields = [result["status"], result["business_date"]]
    if result["status"] == "ERROR":
        print(result["error"], file=sys.stderr)
    else:
        fields.extend(
            [
                f"matched={result['matched_keys']}",
                f"exception_keys={result['exception_keys']}",
                f"unkeyed_rows={result['unkeyed_rows']}",
            ]
        )
        for currency, totals in result["totals_minor"].items():
            fields.append(
                f"{currency} raw delta={money(totals['raw']['delta'])}"
                f" comparable delta={money(totals['comparable']['delta'])}"
            )
    if result.get("attempt_id", result["run_id"]) != result["run_id"]:
        fields.append(f"replay attempt={result['attempt_id']}")
    directory = root / result["run_id"]
    if result["status"] == "ERROR" and not directory.is_dir():
        fields.append(f"attempt={result['run_id']} (no report)")
    else:
        fields.append(directory.relative_to(ROOT).as_posix())
    print(" | ".join(fields))


def demo(root: Path = audit.RUNS) -> int:
    fixtures = ROOT / "tests" / "fixtures"
    if Path.cwd() == ROOT:
        fixtures = fixtures.relative_to(ROOT)
    expected = json.loads((fixtures / "expected.json").read_text(encoding="utf-8"))
    repaired = {
        "status": "PASS",
        "matched_keys": 5,
        "exception_keys": 0,
        "unkeyed_rows": 0,
        "rule_hits": {},
        "compared_keys": 5,
    }
    for filename, oracle in (("target.csv", expected), ("target_repaired.csv", repaired)):
        result = run_batch(date(2026, 1, 15), fixtures / "source.csv", fixtures / filename, root)
        display(result, root)
        differences = [key for key, value in oracle.items() if result.get(key) != value]
        if differences:
            print(f"Demo verification failed for {filename}: {differences}", file=sys.stderr)
            return 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run-root",
        type=Path,
        default=audit.RUNS,
        help="Project-local run directory (default: var/runs)",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    log = commands.add_parser(
        "history", help="Print daily publication, attempts and issues as JSON"
    )
    log.add_argument("--date", type=parse_day, required=True)
    commands.add_parser("demo", help="Verify the defective and repaired snapshots")
    for name, help_text in (
        ("reconcile", "Compare two complete CSV snapshots"),
        ("build", "Run dbt build and export Power BI tables"),
    ):
        single = commands.add_parser(name, help=help_text)
        single.add_argument("--date", type=parse_day, required=True)
        single.add_argument("--source", type=Path, required=True)
        single.add_argument("--target", type=Path, required=True)
    for name in ("generate", "benchmark"):
        command = commands.add_parser(name, help=f"{name.title()} seeded transaction snapshots")
        command.add_argument("--rows", type=int, default=100_000)
        command.add_argument("--seed", type=int, default=20260115)
        if name == "benchmark":
            command.add_argument("--with-dbt", action="store_true")
    args = parser.parse_args()
    try:
        root = (ROOT / args.run_root).resolve()
        if not root.is_relative_to(ROOT):
            parser.error("The run directory must be inside this project")
        if args.command == "history":
            print(json.dumps(audit.history(args.date, root), indent=2))
            return 0
        if args.command == "demo":
            return demo(root)
        if args.command == "build":
            folder = warehouse.build(args.date, args.source, args.target, root)
            print(folder.relative_to(ROOT).as_posix())
            return 0
        if args.command in ("generate", "benchmark"):
            folder = benchmark.execute(
                root,
                args.rows,
                args.seed,
                generate_only=args.command == "generate",
                with_dbt=getattr(args, "with_dbt", False),
            )
            print(folder.relative_to(ROOT).as_posix())
            return 0
        result = run_batch(args.date, args.source, args.target, root)
        display(result, root)
        return EXIT[result["status"]]
    except (OSError, ValueError, sqlite3.Error, duckdb.Error, subprocess.CalledProcessError) as exc:
        print(f"ERROR | {exc}", file=sys.stderr)
        return 2
