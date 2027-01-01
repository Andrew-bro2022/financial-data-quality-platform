# Financial Data Quality & Reconciliation Platform | Implementation checklist

Read [PLAN.md](PLAN.md) first. Check the working tree, repository boundary and Python
environment. Work inside this directory. Use independent synthetic data only. Keep code,
reports and documentation in English and communicate progress in Chinese. Work locally
until publication or deployment is explicitly requested.

The first iteration covers stages 1–3. Verify each item before checking it off.
Record commands, results, limitations and next steps below.

| Path | Responsibility |
| --- | --- |
| `pyproject.toml`, `requirements.lock`, `run.py` | Dependency pins, tool settings and CLI entry point |
| `src/financial_dq/` | Snapshot validation, DuckDB orchestration, reports and sample generation |
| `sql/`, `dbt/` | Input and ledger SQL, shared dbt models, tests and Power BI views |
| `tests/fixtures/`, `tests/` | Hand-checked CSVs, independent expectations, regression, replay and recovery tests |
| `var/` | Ignored local databases, generated snapshots, staging and run outputs |
| `docs/`, `examples/` | Dictionary, architecture, recovery guide and selected synthetic reports |

## 1. Fix the input contract and expected results

- [x] Create an isolated Python environment. Pin DuckDB, pytest and formatting tools. Start with failing tests and derive expectations by hand from the table below.
- [x] Read UTF-8 CSV fields as strings. Preserve side, file and one-based data record number. Require the requested business date and a nonblank ID with leading zeros preserved. Accept only signed BIGINT amounts matching `-?[0-9]+`, CAD/USD and POSTED/REVERSED. Status never changes the sign.
- [x] Create two snapshots and a repaired target with columns `business_date,transaction_id,amount_minor,currency,status`. Use 2026-01-15, CAD and POSTED throughout. A dash indicates an absent row.

| ID | Source cents | Target cents | Expected |
| --- | ---: | ---: | --- |
| A | 10000 | 10000 | MATCH |
| B | 5000 | 4500 | AMOUNT_MISMATCH, −500 |
| C | 2000 | — | SOURCE_ONLY, −2000 |
| D | 3000 | 3000 twice | DUPLICATE_KEY on target, exclude both sides |
| E | 4000 | 4000 | MATCH |
| F | — | 2500 | TARGET_ONLY, +2500 |

The source has 5 rows totalling 24000 and the target has 6 totalling 27000, a difference
of +3000. Quarantine 1 source and 2 target rows. Each comparable side has 4 rows totalling
21000. The full outer join yields 5 keys, 2 exact matches and 3 detail differences.
Including D, the 4 exceptional keys are B, C, D and F. Expect FAIL. Replacing the target
with the source yields 5 matches, no exceptions and PASS.

## 2. Implement layered SQL

- [x] Return ERROR for missing, unreadable, malformed, incomplete or header-only snapshots. Readable row defects yield FAIL. Count unkeyed records separately by side and row number even if the exception key count is zero.
- [x] Count duplicates per side and business key before filtering. Quarantine every row for a defective key across both sides. Mark valid counterparts COUNTERPART_EXCLUDED. Preserve each rule hit and raw record reference.
- [x] Full outer join remaining keys on date and ID. Check presence first, then currency, status and amount. Leave cross-currency deltas null and retain each local amount. Subtract source from target, using zero for the absent side only in one-sided deltas.
- [x] Prove raw equals comparable plus quarantine for counts and wide integer sums by side and currency. Count unsummable records separately. Failed controls yield ERROR. Only a clean, controlled batch can PASS.

## 3. Exercise the CLI and regression suite

- [x] Return 0 for PASS, 1 for FAIL and 2 for ERROR. The demo must verify the expected FAIL and repaired PASS and return 0 on success.

```powershell
python run.py demo
python run.py reconcile --date 2026-01-15 --source tests/fixtures/source.csv --target tests/fixtures/target.csv
python -m pytest -q
```

- [x] Emit `summary.json`, `exceptions.csv` and `quarantine.csv` with rules, keys, raw values and lineage. Test offsetting +100/−100 differences, multiple rules for one key and independent CAD/USD totals.
- [x] Test negative amounts, zero, leading zeros, blank keys, decimals, overflow, wrong dates, duplicates with bad values and missing files. Keep money integral and format to two decimals only for presentation.

## 4. Audit, replay and reporting

- [x] Identify inputs by date, content hashes, rules and processing version. Log each attempt ID, time, outcome and errors. Reuse completed PASS/FAIL results, retry ERROR and serialize publication by business date.
- [x] Keep immutable diagnostics per run. Validate staged outputs before advancing the last PASS pointer. Exercise PASS → defective FAIL → simulated write ERROR → repaired PASS → replay. Preserve history and prevent duplicate exceptions or publication.
- [x] Track first detection and resolution run IDs. Preserve resolved exceptions. Generate Markdown and standalone HTML with rule filters, escaped external text and row lineage. Link curated failure and repair reports from the README.

## 5. Portfolio release

- [x] Migrate stable models to dbt-duckdb with one authoritative implementation. Compare row and control results, add model tests, lineage and Power BI import guidance.
- [x] Configure GitHub Actions for small regressions and the demo. Verify the commands locally. Add a separate fixed-seed 100,000-row generator and benchmark. Report measured environment, timings, injected defects and detections.
- [x] Reproduce the README in a clean environment. Check for private data and machine-specific paths. Feature equal-total failure and repair on the landing page. See PLAN.md for P2 options.
- [ ] After publication is authorized, verify the first hosted GitHub Actions run.

## P2. Local Power BI report

- [x] Build the repaired dbt export and check both revisions against their audit identities.
- [x] Generate an editable three-page PBIP project with embedded synthetic samples.
- [x] Refresh in Power BI Desktop, verify controls, filter duplicate records and save a populated PBIX.
- [x] Check the project generator, bindings, page layout and packaged data model in pytest.

## Verification log

### Stage 1

The initial `python -m pytest -q` failed before the package existed. After implementing
the input contract, 19 tests passed. `python -m pip check`, `ruff check` and
`ruff format --check` passed. The system temporary directory denied access, so pytest
uses an ignored project-local directory. The manual oracle is in `tests/fixtures/expected.json`.
Next, verify the complete batch against that oracle in stage 2.

### Stage 2

After the initial missing-engine test failed, `python -m pytest -q` passed all 34
tests. `ruff check` and `ruff format --check` passed. Both manual snapshots matched
the expected outcomes. Independent count and amount corruption tests raised ControlError.
Next, exercise exit codes and inspect exported diagnostics in stage 3.

### Stage 3

The initial CLI test failed before run.py existed. Final `python -m pytest -q`
passed 49 tests on Windows and Python 3.13.14. `ruff check`, `ruff format --check`
and `python -m pip check` passed. `python run.py demo` verified FAIL → PASS and
returned 0. The single defective reconciliation returned 1. Subprocess tests verified
exit codes 0 and 2 for the repaired and missing targets. Checked both reports in
[examples](examples/) against the manual oracle, including six hits for four keys.
The batch-boundary test exposed slow nested-list binding and platform-dependent
fixture newlines. JSON parameter binding and explicit test line endings resolved both.

At the end of stage 3 each attempt recomputed the result and writes could leave
partial files. Stage 4 addresses publication, replay identity, recovery and history.

### Stage 4

The recovery tests initially failed before the ledger existed. After implementation,
`python -m pytest -q` passed all 60 tests, including 11 recovery cases. `ruff check`,
`ruff format --check` and `python -m pip check` passed. Four independent CLI processes
also produced one canonical result for the same input.

Ran `python run.py demo` twice and inspected `python run.py history --date 2026-01-15`.
Four attempts referenced two result folders. The same five issues remained resolved.
The [recovery drill](docs/recovery.md) verified baseline PASS → FAIL → simulated write
ERROR → retry PASS → replay, including preservation of the previous passing result.
Headless Chrome showed six total hits, two duplicate hits, one amount mismatch and
six hits after resetting the filter. Verified links, input hashes and example files.

The audit store is local. Hard termination or a storage outage can interrupt attempt
logging. The recovery guide explains how to identify committed results.

### Stage 5

Captured stage 4 row and control snapshots before migration. Ran
`python -m pytest tests/test_parity.py -q` against the failed, repaired and mixed inputs.
All six comparisons passed. Each dbt build passed 14 models and 28 data tests.
The [lineage](docs/lineage.md) and [Power BI guide](docs/power-bi.md) document the
two execution paths, export grain and metric definitions.

Ran `python run.py benchmark --rows 100000 --seed 20260115 --with-dbt` twice. Each
path detected the 150 expected hits without a missing or extra finding. The second
run used an independent virtual environment installed offline from the lock file
and a separate project copy. Input hashes and non-timing results agreed.
See the [benchmark report](docs/benchmark.md) for exact measurements.

The initial verification in both environments passed 69 tests. The clean copy passed
the demo, replay, history, single reconciliation with expected exit 1, generation,
build and benchmark commands. Ruff lint and formatting and `python -m pip check`
passed. The [workflow](.github/workflows/ci.yml) is configured for Ubuntu.
Hosted execution remains pending because the project is local. At stage 5, Power BI
exports were validated as CSVs. The local interactive report followed in P2.

### Local release 0.3.0

The final `python -m pytest -q` run passed 72 tests. Three additional checks cover
documentation links, consistency across curated reports and BI tables, and benchmark
reproducibility. The local distribution contains source, models, configuration,
tests, documentation and selected synthetic evidence. Large snapshots, virtual
environments, databases, logs and Git metadata stay outside the archive.

### Local release 0.3.1

Ran `python run.py build` with the repaired snapshot. All 14 models and 28 tests
passed. Generated the [Power BI project](docs/power-bi.md) with
`python scripts/build_powerbi.py`. All 22 project and report JSON definitions
passed the corresponding Microsoft schemas. The first Power Query prototype
failed during refresh. Rebuilding the sample as directly typed inline tables
resolved the issue. The prototype is excluded from the distribution.

Power BI Desktop displayed the original FAIL and repaired PASS. Selecting
DUPLICATE_KEY filtered both evidence tables to target records 3 and 4 for D.
The ledger showed five repaired matches. Saved the populated PBIX locally.
`python -m pytest -q` passed 76 tests. Ruff and `python -m pip check` passed.
The operational rule and processing versions are unchanged. No cloud deployment
or hosted workflow was triggered.

### Portfolio release review

Added a cropped Power BI Desktop capture to the README and linked the failure evidence,
populated report and demo from the opening section. Reviewed the initial Git file set for
local caches, generated databases, private paths and personal account details. The
tracked inputs and reports use synthetic transactions.
