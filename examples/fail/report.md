# Daily reconciliation · 2026-01-15 · FAIL

Investigate the exceptions before accepting this snapshot.

Matched keys **2** · Exception keys **4** · Unkeyed rows **0** · Rule hits **6**

## Control totals

Differences are target minus source in local currency.

| Currency | Population | Source rows | Target rows | Source | Target | Delta |
| --- | --- | --- | --- | --- | --- | --- |
| CAD | Raw | 5 | 6 | 240.00 | 270.00 | 30.00 |
| CAD | Quarantined | 1 | 2 | 30.00 | 60.00 | 30.00 |
| CAD | Comparable | 4 | 4 | 210.00 | 210.00 | 0.00 |

Source rows 5 (1 quarantined, 0 unsummable) · Target rows 6 (2 quarantined, 0 unsummable)

## Transaction evidence

Each row is one rule hit. Raw amounts use minor units. Multiple hits can refer to the same key.

| Key / date | Rule | Source | Target | Delta |
| --- | --- | --- | --- | --- |
| B / 2026-01-15 | AMOUNT_MISMATCH | tests&#92;fixtures&#92;source.csv · row 2 / 5000 minor · CAD · POSTED | tests&#92;fixtures&#92;target.csv · row 2 / 4500 minor · CAD · POSTED | CAD -5.00 |
| C / 2026-01-15 | SOURCE_ONLY | tests&#92;fixtures&#92;source.csv · row 3 / 2000 minor · CAD · POSTED | — | CAD -20.00 |
| D / 2026-01-15 | COUNTERPART_EXCLUDED | tests&#92;fixtures&#92;source.csv · row 4 / 3000 minor · CAD · POSTED | — | — |
| D / 2026-01-15 | DUPLICATE_KEY | — | tests&#92;fixtures&#92;target.csv · row 3 / 3000 minor · CAD · POSTED | — |
| D / 2026-01-15 | DUPLICATE_KEY | — | tests&#92;fixtures&#92;target.csv · row 4 / 3000 minor · CAD · POSTED | — |
| F / 2026-01-15 | TARGET_ONLY | — | tests&#92;fixtures&#92;target.csv · row 6 / 2500 minor · CAD · POSTED | CAD 25.00 |

## Issue history

5 open · 5 newly detected · 0 resolved in this run

| Transaction | Rule | Side | First run | Resolved run |
| --- | --- | --- | --- | --- |
| B / 2026-01-15 | AMOUNT_MISMATCH | both | 20261231T201612248772Z-a191a67f | Open |
| D / 2026-01-15 | COUNTERPART_EXCLUDED | source | 20261231T201612248772Z-a191a67f | Open |
| D / 2026-01-15 | DUPLICATE_KEY | target | 20261231T201612248772Z-a191a67f | Open |
| C / 2026-01-15 | SOURCE_ONLY | source | 20261231T201612248772Z-a191a67f | Open |
| F / 2026-01-15 | TARGET_ONLY | target | 20261231T201612248772Z-a191a67f | Open |

## Input lineage

| Side | Snapshot | SHA-256 |
| --- | --- | --- |
| Source | tests&#92;fixtures&#92;source.csv | 47c87c1fcabf33a5a3fc5b450aa74ebadf78ce62c274ecc9bafa17cad49c33f6 |
| Target | tests&#92;fixtures&#92;target.csv | e4092558360af1eb99437a0740e9d487e7b71be1b9c69987cf1ecc20a6bfe15f |

Run `20261231T201612248772Z-a191a67f` · Rules 1 · Processing 0.3.0 · 2026-12-31T20:16:12.397051+00:00