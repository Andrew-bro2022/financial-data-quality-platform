"""Build one isolated, tested dbt warehouse and export Power BI tables."""

import os
import subprocess
import sysconfig
from datetime import date
from pathlib import Path
from uuid import uuid4

import duckdb

from . import ROOT, audit, engine, models
from .inputs import load_inputs
from .reports import PROCESSING_VERSION

EXPORTS = {
    "bi_batch": "batch_id",
    "bi_controls": "side, currency",
    "bi_transactions": "transaction_id",
    "bi_findings": "business_date, transaction_id, source_row, target_row, rule",
}


def build(day: date, source: Path, target: Path, root: Path) -> Path:
    folder = root.resolve() / "warehouse" / uuid4().hex[:12]
    folder.mkdir(parents=True)
    path = folder / "warehouse.duckdb"
    with duckdb.connect(str(path)) as db:
        inputs = load_inputs(db, source, target)
        identity = audit.fingerprint(day, inputs, engine.RULE_VERSION, PROCESSING_VERSION)
        models.context(db, day, identity)

    exe = Path(sysconfig.get_path("scripts")) / ("dbt.exe" if os.name == "nt" else "dbt")
    env = {
        **os.environ,
        "FINANCIAL_DQ_DATABASE": path.as_posix(),
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        "DBT_USE_COLORS": "false",
        "DBT_VERSION_CHECK": "false",
        "DBT_LOG_PATH": str(folder / "logs"),
        "DBT_TARGET_PATH": str(folder / "target"),
    }
    subprocess.run(
        [str(exe), "build", "--profiles-dir", "."], cwd=ROOT / "dbt", env=env, check=True
    )
    # Expose the export directory only when every model and test has passed.
    stage = folder / ".export"
    stage.mkdir()
    with duckdb.connect(str(path), read_only=True) as db:
        for name, order in EXPORTS.items():
            db.execute(
                f"COPY (SELECT * FROM {name} ORDER BY {order}) TO ? (FORMAT CSV, HEADER)",
                [str(stage / f"{name}.csv")],
            )
    stage.rename(folder / "power_bi")
    return folder
