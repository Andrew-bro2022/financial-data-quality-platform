# Financial Data Quality & Reconciliation Platform | Project plan

This portfolio project uses independently generated banking transactions to answer three
operational questions for data engineering, analytics engineering, data quality and financial
automation teams in Canada.

1. Do the source and target systems agree for the business day?
2. Which transactions need investigation, and which rule did each violate?
3. How can an operator prove that a corrected snapshot resolved the incident?

Local implementation stages 1–5 are complete. Read [IMPLEMENT.md](IMPLEMENT.md) for the
checklist and verification log. Communicate progress in Chinese. Write code, reports,
documentation and recruiter-facing material in English. Use original rules and synthetic
inputs only. Exclude employer files, internal settings and personal information.

## Demonstration goals

- Run one local command to reconcile a pair of daily snapshots.
- Drill from control totals to individual rules, raw values, differences and source records.
- Supply a repaired target and demonstrate FAIL → PASS. Keep the original exceptions, the
  resolution run ID and the last published passing report.
- Replay the same inputs without duplicating transactions, exceptions or notifications.
  Demonstrate safe retry after a simulated failure.

## Roadmap

| Milestone | Scope |
| --- | --- |
| P0 · Local core | Deterministic Python snapshots, DuckDB SQL staging, validation and reconciliation, pytest regression, CSV, Markdown and standalone HTML reports |
| P1 · Portfolio release | Stable models in dbt-duckdb, uniqueness, null and relationship tests, lineage, revisions, recovery drill, CI, a 100,000-row benchmark and Power BI import tables with metric definitions |
| P2 · Extensions | The [Power BI dashboard](docs/power-bi.md) is available locally. PostgreSQL, Airflow, Great Expectations and a measured PySpark comparison remain optional. |

## Accounting and control policy

Each batch contains two full snapshots with the same posting basis, currency scope and
date range. The business key combines the posting date and transaction ID. Store signed
integer minor units. Reconcile CAD and USD separately within a batch.

- **Input quality.** Check readability, required columns, date, ID, status, currency, amount
  precision and duplicate keys. Treat an unavailable side or unusable file as ERROR.
- **Detail comparison.** Isolate invalid records and duplicate keys first. Full outer join
  the remaining unique records. Detect one-sided entries and amount, status or currency
  differences. Retain each rule hit and count distinct exceptional keys.
- **Controls.** Show raw and eligible row counts, matches, exceptions, source and target
  totals and deltas. Separate parseable raw amounts, comparable amounts and quarantine.
  Use target minus source throughout, with a separate ledger for each currency.
- **Audit and publication.** Capture input hashes, rule version, execution time, status and
  row lineage. Business differences yield FAIL and processing failures yield ERROR. Save
  diagnostics for both and preserve the last published PASS.

## Acceptance criteria

| Scenario | Required evidence |
| --- | --- |
| Identical valid snapshots | PASS, a one-to-one match on all keys and zero delta per currency |
| Offsetting errors | FAIL with two identified amount errors even when totals agree |
| Duplicate keys or invalid fields | Quarantine reasons and record numbers, without join amplification |
| Revision, replay and retry | Traceable history, idempotent replay and a successful repair |
| Scale | At least 100,000 seeded source transactions, measured environment, counts, timings and rule hits |

The release README should lead with the failure and repair, one demo command, a diagram
and links to synthetic reports. Explain keys, missing values, precision, error classification
and recovery. Run small regressions in GitHub Actions and make large runs manual.
Complete and validate locally before any decision to publish, deploy or pin the repository.
