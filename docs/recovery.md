# Daily audit and recovery

## Reproduce a repair

Use a new project-local store for an isolated exercise. All inputs in this repository
are synthetic. Keep a separate store for each independent transaction feed.

```powershell
python run.py --run-root var/drill demo
python run.py --run-root var/drill demo
python run.py --run-root var/drill history --date 2026-01-15
```

Look up `last_pass` in the JSON and open `var/drill/<last_pass>/report.html`. Verify the
five matched keys. In the issue table, use the first run ID for transaction B to find
the original report. The source and target values on data row 2 differ by CAD 5.00.
The failed report retains the evidence exactly as observed. Its resolution appears in
the repaired report and in the audit ledger.

## Identity and publication

The Python runner reads both files once. The ordered source and target SHA-256 values,
requested business date, rule version and processing version form the identity. File
paths are lineage only. Identical bytes under different names reuse an existing result.
Different line endings or row order create a new revision. Increment the rule version
when business logic changes and the processing version when report or execution semantics
change.

DuckDB performs the analytical work. The standard-library SQLite driver maintains a
small [ledger](../sql/audit/schema.sql) in `<run-root>/audit/YYYY-MM-DD.sqlite3`.
A write transaction starts before identity lookup and serializes attempts for that
date. The ledger records the invocation ID, result ID, identity when available, input
paths, versions, UTC timestamps, status and error. A replay has different invocation
and result IDs. The result directory belongs to the original run.

1. For a new identity, calculate the comparison and issue changes in the daily transaction.
2. Write CSV files in a temporary sibling directory and compare every field against the
   ordered DuckDB results. Check row counts, JSON round-trip and rendered files.
3. Record the report checksums, rename the directory on the same filesystem and commit
   the transaction. The `last_pass` view selects the most recent committed, original PASS.
4. On an ordinary processing or write failure, roll back issue changes and record ERROR.
   Failed attempts are eligible for retry. A business FAIL retains diagnostics and may
   open or close issues while leaving the prior passing publication in place.

A known identity is always a historical replay. It checks report hashes and records a
new attempt without changing publication or issue state. This also applies if an older
snapshot is submitted after newer data. There is no automatic rollback to historical data.

## Issue identity

A keyed issue groups a rule, date, ID and affected side. Multiple duplicate rows remain
separate CSV hits. For incomplete keys, the side and one-based record number distinguish
records within the snapshot. Reordering unkeyed rows can change their inferred continuity.
A new complete comparison closes previously open issues absent from that revision.
A recurrence in a later, distinct revision starts a new episode. ERROR and replay never
resolve or reopen issues.

## Failure drill

```powershell
python -m pytest -q tests/test_recovery.py
```

The main test uses the same valid rows in a different order for the original baseline.
This keeps the repaired snapshot distinct so the test exercises a real publication.

| Event | Expected last PASS | Expected issue state |
| --- | --- | --- |
| Publish valid baseline | Baseline | None |
| Reconcile defective target | Baseline | Five open |
| Simulate a write failure during repair | Baseline | Five open |
| Retry the same repaired bytes | Repair | Five resolved |
| Replay repair, failure and baseline | Repair | Original five remain resolved |

The suite also checks concurrent attempts, staged value corruption, rename failure,
partial repairs, version changes, missing key identity and report integrity.

## Operator checks

- **FAIL** — Review the rule filter and source records. Deliver a corrected full snapshot
  for the same day. Preserve both directories and inspect the new resolution IDs.
- **ERROR** — Read the error in `history`. Correct file access, structure or storage and
  retry. If a cached file fails verification, restore the exact artifact from a trusted
  backup. A separate store can reproduce the calculation without changing the old ledger.
- **Interrupted process** — Treat the ledger as authoritative. A hard stop between rename
  and commit may leave an unreferenced folder. Ignore unregistered folders and retry.
  If the ledger itself is unavailable, an attempt may have no durable record. Restore
  storage access and check the last committed result before restarting.

This is a single-machine workflow. Retain the ledger and result directories together.
The application never overwrites a completed run. Local filesystem permissions still
allow manual edits. Hash checks detect changed report files on replay.
