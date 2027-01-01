import json

import pytest

from financial_dq import benchmark


def test_reproducible_generator(tmp_path):
    one, two = tmp_path / "a", tmp_path / "b"
    for folder in (one, two):
        benchmark.generate(folder, 100, 137)
    for name in ("source.csv", "target.csv", "injections.json", "expected.csv"):
        assert (one / name).read_bytes() == (two / name).read_bytes()
    assert benchmark.findings(one / "expected.csv").total() == 15
    assert len(json.loads((one / "injections.json").read_text())["injections"]) == 10


def test_small_benchmark(tmp_path):
    folder = benchmark.execute(tmp_path, 80, 42, generate_only=False, with_dbt=False)
    result = json.loads((folder / "benchmark.json").read_text())
    assert result["differences"] == {"missing": 0, "unexpected": 0}
    assert result["actual_hits"] == 15
    assert result["matched_keys"] == 72
    assert result["raw_rows"] == {"source": 80, "target": 82}
    assert result["exception_keys"] == 9
    assert result["unkeyed_rows"] == 1
    assert result["quarantined_rows"] == {"source": 3, "target": 5}


def test_too_small_for_distinct_injections(tmp_path):
    with pytest.raises(ValueError, match="eight"):
        benchmark.generate(tmp_path / "small", 7, 42)
