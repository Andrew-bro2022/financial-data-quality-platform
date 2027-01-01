from datetime import date

import duckdb
import pytest

from financial_dq import models, sql


@pytest.mark.parametrize(
    "text,expected",
    [
        ("0", 0),
        ("-009", -9),
        ("1.0", None),
        ("+9", None),
        (" 10", None),
        ("1e2", None),
        ("", None),
        ("9223372036854775808", None),
        ("-9223372036854775808", -(2**63)),
    ],
)
def test_staging(text, expected):
    with duckdb.connect() as db:
        db.execute(sql("staging/raw.sql"))
        db.execute(
            "INSERT INTO raw VALUES ('source','s',1,'2026-01-15','001',?,'USD','REVERSED')", [text]
        )
        models.context(db, date(2026, 1, 15), "fixture")
        db.execute("CREATE TEMP TABLE staged AS " + models.statement("staging/staged"))
        assert db.sql("""
            SELECT valid_day, key_id, amount, unit, valid_status FROM staged
        """).fetchone() == (True, "001", expected, "USD", True)
