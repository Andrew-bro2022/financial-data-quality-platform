"""Run the dbt SELECT statements directly in the CLI's private connection."""

from datetime import date

import duckdb
from jinja2 import Environment, StrictUndefined

from . import ROOT

SQL = Environment(undefined=StrictUndefined, keep_trailing_newline=True)
MODELS = ROOT / "dbt" / "models"


def context(db: duckdb.DuckDBPyConnection, day: date, batch_id: str) -> None:
    db.execute(
        "CREATE TABLE request_context AS SELECT ?::DATE business_date, ?::VARCHAR batch_id",
        [day, batch_id],
    )


def statement(model: str) -> str:
    # All dependencies are already local to this connection. No CSV value
    # enters Jinja. The full dbt build resolves the same refs through its DAG.
    text = (MODELS / f"{model}.sql").read_text(encoding="utf-8")
    return SQL.from_string(text).render(ref=lambda name: name, source=lambda _, name: name)


def materialize(db: duckdb.DuckDBPyConnection) -> None:
    for model in (
        "staging/staged",
        "quality/classified",
        "quality/comparable",
        "quality/quarantine",
        "reconciliation/comparison",
        "reconciliation/exceptions",
    ):
        name = model.split("/")[1]
        db.execute(f"CREATE TEMP TABLE {name} AS {statement(model)}")
