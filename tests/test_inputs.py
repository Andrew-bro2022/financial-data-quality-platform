from pathlib import Path

import duckdb
import pytest

from financial_dq.inputs import InputError, load_inputs

FIXTURES = Path(__file__).parent / "fixtures"
HEADER = "business_date,transaction_id,amount_minor,currency,status\n"


def test_raw_snapshot_lineage():
    source = FIXTURES / "source.csv"
    target = FIXTURES / "target.csv"
    with duckdb.connect() as db:
        load_inputs(db, source, target)
        assert db.sql("""
            SELECT side, count(*), sum(amount_minor::BIGINT)
            FROM raw GROUP BY side ORDER BY side
        """).fetchall() == [("source", 5, 24000), ("target", 6, 27000)]
        assert db.sql("""
            SELECT side, file_name, row_num, amount_minor
            FROM raw WHERE transaction_id = 'D' ORDER BY side, row_num
        """).fetchall() == [
            ("source", str(source), 4, "3000"),
            ("target", str(target), 3, "3000"),
            ("target", str(target), 4, "3000"),
        ]
    assert source.read_bytes() == (FIXTURES / "target_repaired.csv").read_bytes()


def test_preserve_raw_strings(tmp_path):
    file = tmp_path / "snapshot.csv"
    file.write_text(HEADER + "2026-01-15,0001,-003,,REVERSED\n", encoding="utf-8-sig")
    with duckdb.connect() as db:
        load_inputs(db, file, file)
        assert db.sql("""
            SELECT DISTINCT business_date, transaction_id, amount_minor, currency, status FROM raw
        """).fetchall() == [("2026-01-15", "0001", "-003", "", "REVERSED")]


@pytest.mark.parametrize(
    "content",
    [
        None,
        b"",
        HEADER.encode(),
        b"transaction_id\nA\n",
        (HEADER + "too,few\n").encode(),
        (HEADER + '"unterminated').encode(),
        HEADER.encode() + b"\xff",
        (HEADER.rstrip() + ",status\n").encode(),
    ],
)
def test_broken_snapshot(tmp_path, content):
    target = tmp_path / "invalid.csv"
    if content is not None:
        target.write_bytes(content)
    with duckdb.connect() as db, pytest.raises(InputError, match="target"):
        load_inputs(db, FIXTURES / "source.csv", target)


def test_batch_boundary_preserves_logical_record_numbers(tmp_path):
    file = tmp_path / "large.csv"
    file.write_text(
        HEADER
        + "".join(f"2026-01-15,{i},1,CAD,POSTED\n" for i in range(1, 10001))
        + '2026-01-15,"two\nlines",1,CAD,POSTED\n',
        encoding="utf-8",
        newline="",
    )
    with duckdb.connect() as db:
        load_inputs(db, file, FIXTURES / "source.csv")
        assert db.sql("""
            SELECT row_num, transaction_id FROM raw
            WHERE side = 'source' AND row_num >= 10000 ORDER BY row_num
        """).fetchall() == [(10000, "10000"), (10001, "two\nlines")]
