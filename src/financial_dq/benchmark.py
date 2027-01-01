"""Generate independent synthetic snapshots and check every injected finding."""

import csv
import json
import os
import platform
import random
from collections import Counter
from datetime import date
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from . import audit, reports, warehouse
from .inputs import FIELDS

DAY = date(2026, 1, 15)
EVIDENCE = ("transaction_id", "rule", "source_row", "target_row", "delta_minor")
CASES = ("plus", "minus", "multi", "currency", "duplicate", "missing", "decimal", "status")


def generate(folder: Path, size: int, seed: int) -> dict:
    if size < len(CASES):
        raise ValueError("At least eight source rows are required")
    folder.mkdir(parents=True)
    rng = random.Random(seed)
    groups = max(1, size // 10_000)
    positions = rng.sample(range(1, size + 1), len(CASES) * groups)
    plan = dict(zip(positions, CASES * groups, strict=True))
    injections = []
    target_row = 0
    with (
        (folder / "source.csv").open("w", encoding="utf-8", newline="") as left,
        (folder / "target.csv").open("w", encoding="utf-8", newline="") as right,
        (folder / "expected.csv").open("w", encoding="utf-8", newline="") as expected,
    ):
        source, target, hits = map(csv.writer, (left, right, expected))
        source.writerow(FIELDS)
        target.writerow(FIELDS)
        hits.writerow(EVIDENCE)
        for i in range(1, size + 1):
            key = f"{i:012}"
            case = plan.get(i)
            unit = "CAD" if case in ("plus", "minus") else rng.choice(("CAD", "USD"))
            status = "REVERSED" if rng.randrange(10) == 0 else "POSTED"
            amount = rng.randrange(1, 500_001) * (-1 if status == "REVERSED" else 1)
            source.writerow((DAY, key, amount, unit, status))
            if case:
                injections.append({"case": case, "transaction_id": key, "source_row": i})
            if case == "missing":
                hits.writerow((key, "SOURCE_ONLY", i, None, -amount))
                continue
            target_row += 1
            value, currency, state = amount, unit, status
            if case in ("plus", "minus", "multi"):
                delta = -100 if case == "minus" else 100
                value += delta
                hits.writerow((key, "AMOUNT_MISMATCH", i, target_row, delta))
                if case == "multi":
                    state = "REVERSED" if status == "POSTED" else "POSTED"
                    hits.writerow((key, "STATUS_MISMATCH", i, target_row, delta))
            elif case == "currency":
                currency = "USD" if unit == "CAD" else "CAD"
                hits.writerow((key, "CURRENCY_MISMATCH", i, target_row, None))
            elif case in ("duplicate", "decimal", "status"):
                hits.writerow((key, "COUNTERPART_EXCLUDED", i, None, None))
                if case == "duplicate":
                    target.writerow((DAY, key, value, currency, state))
                    hits.writerow((key, "DUPLICATE_KEY", None, target_row, None))
                    target_row += 1
                    hits.writerow((key, "DUPLICATE_KEY", None, target_row, None))
                elif case == "decimal":
                    value = f"{amount}.5"
                    hits.writerow((key, "INVALID_AMOUNT", None, target_row, None))
                else:
                    state = "PENDING"
                    hits.writerow((key, "INVALID_STATUS", None, target_row, None))
            target.writerow((DAY, key, value, currency, state))

        for j in range(groups):
            for key, case, rule, delta in [
                (f"X{j:011}", "extra", "TARGET_ONLY", 725),
                ("", "blank_id", "INVALID_TRANSACTION_ID", None),
            ]:
                target_row += 1
                target.writerow((DAY, key, 725, "USD", "POSTED"))
                injections.append({"case": case, "transaction_id": key, "target_row": target_row})
                hits.writerow((key, rule, None, target_row, delta))
    plan_summary = {
        "seed": seed,
        "source_rows": size,
        "target_rows": target_row,
        "injections": injections,
    }
    (folder / "injections.json").write_text(
        json.dumps(plan_summary, indent=2) + "\n", encoding="utf-8"
    )
    return plan_summary


def findings(path: Path) -> Counter:
    with path.open(encoding="utf-8", newline="") as stream:
        return Counter(tuple(row[k] for k in EVIDENCE) for row in csv.DictReader(stream))


def execute(root: Path, size: int, seed: int, *, generate_only: bool, with_dbt: bool) -> Path:
    # A new store prevents the benchmark from hitting the replay cache.
    folder = root / "benchmarks" / uuid4().hex[:12]
    start = perf_counter()
    plan = generate(folder, size, seed)
    generated = perf_counter()
    if generate_only:
        return folder
    left, right = folder / "source.csv", folder / "target.csv"
    result = reports.run_batch(DAY, left, right, folder / "runs")
    finished = perf_counter()
    if result["status"] != "FAIL":
        raise ValueError(result.get("error", "The injected defects should produce FAIL"))
    expected = findings(folder / "expected.csv")
    detected = findings(folder / "runs" / result["run_id"] / "exceptions.csv")
    timings = {
        "generation": round(generated - start, 4),
        "local_reconciliation": round(finished - generated, 4),
    }
    errors = {"unexpected": (detected - expected).total(), "missing": (expected - detected).total()}
    if with_dbt:
        start = perf_counter()
        build = warehouse.build(DAY, left, right, folder)
        timings["dbt_build_and_export"] = round(perf_counter() - start, 4)
        actual = findings(build / "power_bi" / "bi_findings.csv")
        errors.update(
            dbt_unexpected=(actual - expected).total(), dbt_missing=(expected - actual).total()
        )
    summary = {
        "environment": {
            "system": platform.platform(),
            "architecture": platform.machine(),
            "logical_cpus": os.cpu_count(),
            "python": platform.python_version(),
            **{p: version(p) for p in ("duckdb", "dbt-core", "dbt-duckdb")},
        },
        "seed": seed,
        "business_date": DAY.isoformat(),
        "seconds": timings,
        "input_sha256": {"source": audit.checksum(left), "target": audit.checksum(right)},
        "injected_cases": dict(Counter(item["case"] for item in plan["injections"])),
        "expected_hits": expected.total(),
        "actual_hits": detected.total(),
        "differences": errors,
        **{
            k: result[k]
            for k in (
                "status",
                "raw_rows",
                "quarantined_rows",
                "matched_keys",
                "exception_keys",
                "unkeyed_rows",
                "rule_hits",
                "totals_minor",
            )
        },
    }
    (folder / "benchmark.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if any(errors.values()) or result["raw_rows"] != {
        "source": size,
        "target": plan["target_rows"],
    }:
        raise ValueError(f"Benchmark validation failed. Inspect {folder}")
    return folder
