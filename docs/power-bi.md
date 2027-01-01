# Power BI | Daily Controls

Open [Daily Controls.pbix](../powerbi/dashboard/Daily%20Controls.pbix) in Power BI Desktop
for a populated local report. The [PBIP project](../powerbi/dashboard/Daily%20Controls.pbip)
includes the editable report definition and semantic model. Keep its sibling folders
together. Select **Refresh now** when opening the project without a data cache.
Both formats use only the [original](../examples/power_bi/) and
[repaired](../examples/power_bi_repaired/) synthetic exports for 15 January 2026.

## Walkthrough

| Page | Action | Expected evidence |
| --- | --- | --- |
| Reconciliation | Compare both revisions, then select the original. | Raw CAD delta 30.00, comparable delta 0.00, four exception keys and six rule hits. |
| Investigation | Select the DUPLICATE_KEY bar. Select it again to clear. | Two hits for D with target rows 3 and 4. Source row 4 is separately classified as COUNTERPART_EXCLUDED. |
| Ledger | Select the repaired revision. | Five eligible transactions, five matches, no excluded rows. |

The project has a one-to-many relationship from Revisions to each of Controls,
Comparison and Evidence using the full batch ID. The report compares two revisions
on the same day. Its monetary measures require a single revision and currency per cell.
Control totals use major units. Evidence and ledger fields retain original minor units.
Row references are one-based record numbers, even when Desktop displays trailing zeros.

## Rebuild the editable project

Close the project before regenerating its tracked definition files. Run
`python scripts/build_powerbi.py` from the repository root. The generator turns the
two small, curated CSV sets into typed Power Query tables. It writes no credentials,
local filesystem references or remote data connections. Refreshing Desktop reloads
those embedded snapshots. Running a new dbt build leaves this demonstration unchanged.

For a new demonstration, first verify a pair of exports and their matching summaries.
Regenerate the project, refresh it and use **Save As** in Desktop to produce an updated
PBIX. The generator writes the PBIP source only. Use the CSV import workflow below for
large or unrelated batches. See Microsoft's [report folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-report)
and [semantic model folder](https://learn.microsoft.com/en-us/power-bi/developer/projects/projects-dataset)
references for the project formats.

## Import another batch

Run the [analytics build](../README.md#build-the-analytics-tables) or use the
[small synthetic export](../examples/power_bi/). Each directory describes one batch.
When combining revisions, include each batch ID only once.

| CSV | Grain | Intended use |
| --- | --- | --- |
| [bi_batch](../examples/power_bi/bi_batch.csv) | One business date and input identity | Status, match counts, distinct exception keys and unkeyed rows |
| [bi_controls](../examples/power_bi/bi_controls.csv) | One batch, side and currency | Raw, quarantined and comparable row counts and signed totals |
| [bi_transactions](../examples/power_bi/bi_transactions.csv) | One comparable key, including one-sided keys | Amount differences and match flags |
| [bi_findings](../examples/power_bi/bi_findings.csv) | One rule hit per key or excluded record | Drill-through to original fields and row references |

### Column types and relationships

1. Import the four UTF-8 CSVs as separate tables. Keep the file stems as table names.
   In Power Query, remove automatic type conversion before it strips leading zeros.
2. Set batch IDs, transaction IDs, rule codes, raw evidence fields and filenames to Text.
   Use Date for the batch business date. Keep the findings date as Text to retain
   malformed input. Use Whole Number for row counts and references and True/False
   for `is_match` and `balanced`.
3. The example amounts fit signed 64-bit integers. Use Whole Number for their minor units.
   For other datasets check ranges first. Keep wider totals and deltas as Text and use
   DuckDB for exact aggregation. Retain blank cross-currency differences as null.
4. Create single-direction one-to-many relationships from `bi_batch[batch_id]` to the
   same column in each of the other three tables. Keep the three fact tables separate.
   Filter the report to one batch. Currency filters on controls do not filter other facts.

## Suggested measures

Use the following measure on a matrix grouped by `bi_controls[currency]`. A multi-currency
total or an unknown currency produces a blank. A missing side contributes zero.

```dax
Comparable Delta =
VAR Unit = SELECTEDVALUE(bi_controls[currency])
VAR SourceMinor =
    CALCULATE(SUM(bi_controls[comparable_minor]), bi_controls[side] = "source")
VAR TargetMinor =
    CALCULATE(SUM(bi_controls[comparable_minor]), bi_controls[side] = "target")
RETURN
    IF(
        HASONEVALUE(bi_batch[batch_id]) && NOT ISBLANK(Unit),
        DIVIDE(COALESCE(TargetMinor, 0) - COALESCE(SourceMinor, 0), 100)
    )
```

```dax
Rule Hits = COALESCE(COUNTROWS(bi_findings), 0)
```

Use `bi_batch[exception_keys]` and `bi_batch[unkeyed_rows]` as separate cards for the
selected batch. The sample has four exceptional keys and six hits despite a zero CAD
comparable delta. Never sum the findings delta across rules. A single transaction can
trigger multiple rules. Display the source and target row numbers for drill-through.
Quarantined amounts remain in the controls even though their keys are absent from
the comparable transaction table.
