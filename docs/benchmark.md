# Synthetic reconciliation benchmark

Two measured local runs used 100,000 source records and 100,020 target records.
The local runner and dbt export each matched every one of the 150 expected findings.
The batch decision was **FAIL** as intended. The benchmark returned 0 after verifying
the expected defects.

```powershell
python run.py benchmark --rows 100000 --seed 20260115 --with-dbt
```

[Measured output](../examples/benchmark/benchmark.json) · [Injection log](../examples/benchmark/injections.json) · [Expected hits](../examples/benchmark/expected.csv)

## Measurement boundaries

Windows 10 build 19045, AMD64, 16 logical CPUs, Python 3.13.14, DuckDB 1.4.4,
dbt-core 1.10.15 and dbt-duckdb 1.10.1. The dbt profile uses two threads.
Each invocation allocates a fresh store to avoid reusing completed results.

| Operation | First run | [Clean environment](../examples/benchmark/clean-run.json) | Included work |
| --- | ---: | ---: | --- |
| Generate fixtures | 0.5780 s | 0.6457 s | CSV snapshots, injection log and independent expected hits |
| Local reconciliation | 2.9442 s | 3.2586 s | Input hashes, loading, SQL, controls, audit transaction and validated reports |
| dbt build and export | 11.8084 s | 12.4503 s | Reload inputs, start dbt, build 14 models, run 28 tests and export four CSVs |

The [runner](../src/financial_dq/benchmark.py) uses a monotonic performance counter.
Timings exclude Python startup, dependency setup and the final comparison with the oracle.
The two execution paths do different work. The second run used a separate source copy
and virtual environment on the same machine. The input hashes and every non-timing
field agreed across both runs. These observations do not establish a throughput guarantee.

## Defects and verification

The seed selects distinct source positions. For this run, each of the following
ten scenarios occurs ten times.

| Scenario | Expected hits across ten cases |
| --- | ---: |
| CAD +100 minor units | 10 amount mismatches |
| CAD −100 minor units | 10 amount mismatches |
| Amount and status changed together | 10 amount and 10 status mismatches |
| Currency changed | 10 currency mismatches with blank delta |
| Duplicated target | 20 duplicate hits and 10 excluded counterparts |
| Missing target | 10 source-only |
| Decimal amount | 10 invalid amounts and 10 excluded counterparts |
| Unsupported status | 10 invalid statuses and 10 excluded counterparts |
| Extra target | 10 target-only |
| Blank target ID | 10 invalid IDs |

The generator records expected hits during injection, before running SQL.
The verifier compares multisets of transaction ID, rule, source row, target row and
signed delta. This catches missing, extra and repeated findings even if counts agree.
Both paths had zero unexpected and zero missing hits for this fixture.

There were 99,920 exact matches, 90 exceptional keys and 10 additional unkeyed rows.
Quarantine held 30 source and 50 target rows. The comparable target-minus-source
differences were CAD −11,714.75 and USD −9,047.67. See the JSON for integer totals
and file hashes. Large CSVs and generated databases stay under the ignored `var/` directory.
