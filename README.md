# Financial Data Quality & Reconciliation Platform

**A zero balance difference can hide transaction errors.** After quarantine, both sides
total CAD 210.00, yet four transaction keys have findings. The repaired snapshot matches
all five transactions.

This banking data engineering portfolio project uses Python, DuckDB and dbt to reconcile
synthetic daily snapshots, trace findings to their source records and verify repairs.

![Power BI reconciliation overview showing four exception keys at zero comparable delta and five exact matches after repair](docs/power-bi-overview.png)

| 2026-01-15 | Raw source / target | Comparable source / target | Matched keys | Exception keys |
| --- | ---: | ---: | ---: | ---: |
| [FAIL](examples/fail/report.md) | CAD 240 / 270 | CAD 210 / 210 | 2 | 4 |
| [PASS after repair](examples/pass/report.md) | CAD 240 / 240 | CAD 240 / 240 | 5 | 0 |

[Open in Power BI Desktop](powerbi/dashboard/Daily%20Controls.pbix) ·
[Review the six rule hits](examples/fail/exceptions.csv) ·
[Run the demo](#run-locally) · [Read the 100,000-row benchmark](docs/benchmark.md)

The target understates B by CAD 5, omits C worth CAD 20 and adds F worth CAD 25.
These differences cancel. D appears twice in the target, so both copies and their
source counterpart leave the comparison. A and E match. The repaired target restores
all five source transactions exactly once. The HTML reports run offline in a browser.
Filter the failed report by `DUPLICATE_KEY` and find both run IDs for D in the repaired
report. [Failed HTML report](examples/fail/report.html) ·
[Repaired HTML report](examples/pass/report.html) · [Editable Power BI project](powerbi/dashboard/Daily%20Controls.pbip)

```mermaid
flowchart LR
    I[Two UTF-8 snapshots] --> S[Raw strings and lineage]
    S --> Q[Field rules and duplicate counts]
    Q --> X[Quarantine]
    Q --> J[Full outer join]
    S --> C[Per-currency controls]
    X --> C
    J --> C
    C --> R[Validate CSV, JSON, Markdown and HTML]
    R --> A[SQLite audit ledger by day]
    A --> P[Last published PASS]
    J --> M[dbt reporting models]
    C --> M
    M --> B[Four Power BI tables]
```

## Run locally

Use Python 3.13 from the repository root. The locked environment was tested on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock
python run.py demo
```

The demo checks both outcomes against hand-calculated expectations and returns 0 when
they agree. For one business date, run the following command. The defective fixture
intentionally returns 1. Use `tests/fixtures/target_repaired.csv` for a passing comparison.

```powershell
python run.py reconcile --date 2026-01-15 --source tests/fixtures/source.csv --target tests/fixtures/target.csv
```

| Exit | Outcome | Operator action |
| ---: | --- | --- |
| 0 | PASS | All controls balance and every key matches. |
| 1 | FAIL | Review rule hits and quarantined records, then correct the snapshot. |
| 2 | ERROR | Check the command, file structure, processing controls or output location. |

Each batch prints its directory under `var/runs/<run_id>/`. Start with `report.html`
or use `summary.json` for automation. ERROR attempts record a reason in the ledger
and write a summary when storage permits.
For completed comparisons, `exceptions.csv` has one record per hit and `quarantine.csv`
has one record per excluded input row. A passing batch produces header-only CSVs.
Use only independently generated synthetic data. Import raw IDs and amounts as text
when reviewing CSVs in a spreadsheet.

## Verify a repair and a replay

```powershell
python run.py demo
python run.py history --date 2026-01-15
```

Running the demo twice in a fresh store creates four attempts and two immutable result
directories. The six initial hits represent five issues on four keys. The two target
duplicates for D share one issue. Its excluded source counterpart has a separate issue.
The repaired run resolves all five. Replaying either snapshot leaves the publication and
resolution history unchanged.

## Build the analytics tables

The [Daily Controls report](powerbi/dashboard/Daily%20Controls.pbix) comes with both
synthetic revisions. Open **Investigation** and select `DUPLICATE_KEY` to trace D to
target rows 3 and 4. On **Ledger**, select the repaired revision to check all five
transactions. The command below builds a separate export from a single pair of files.

```powershell
python run.py build --date 2026-01-15 --source tests/fixtures/source.csv --target tests/fixtures/target.csv
```

The [dbt project](dbt/) runs 14 models and 28 data tests. The command prints a new
directory under `var/runs/warehouse/` with a DuckDB file, dbt artifacts and four CSVs
in `power_bi/`. Build success means the models passed their tests. The defective
sample still carries the business result FAIL in `bi_batch.csv`.

The CLI and dbt build use the same [model SQL](dbt/models/). See the
[lineage and migration checks](docs/lineage.md) and [Power BI guide](docs/power-bi.md).

## Reproduce the scale check

```powershell
python run.py benchmark --rows 100000 --seed 20260115 --with-dbt
```

The [benchmark](docs/benchmark.md) creates fresh synthetic files, runs the local
pipeline and dbt, and compares each hit with the independent injection log.
Use `python run.py generate --rows 100000 --seed 20260115` to create only the inputs
and expected evidence. Both commands print their output folder.

## Verify the implementation

```powershell
python -m pytest -q
ruff check
ruff format --check
```

The [tests](tests/) cover the manual oracle, invalid snapshots, offsetting errors,
cross-currency comparisons, integer limits, injected control failures and CLI exit codes.

Read the [rule reference](docs/rules.md), follow the [recovery drill](docs/recovery.md)
or inspect the [implementation checklist](IMPLEMENT.md). The [CI workflow](.github/workflows/ci.yml)
runs the small fixtures, dbt parity checks and demo. The scale check is manual.
