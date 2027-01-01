# Daily reconciliation · 2026-01-15 · PASS

All comparable keys match. No records were quarantined.

Matched keys **5** · Exception keys **0** · Unkeyed rows **0** · Rule hits **0**

## Control totals

Differences are target minus source in local currency.

| Currency | Population | Source rows | Target rows | Source | Target | Delta |
| --- | --- | --- | --- | --- | --- | --- |
| CAD | Raw | 5 | 5 | 240.00 | 240.00 | 0.00 |
| CAD | Quarantined | 0 | 0 | 0.00 | 0.00 | 0.00 |
| CAD | Comparable | 5 | 5 | 240.00 | 240.00 | 0.00 |

Source rows 5 (0 quarantined, 0 unsummable) · Target rows 5 (0 quarantined, 0 unsummable)

## Transaction evidence

No rule hits.



## Issue history

0 open · 0 newly detected · 5 resolved in this run

| Transaction | Rule | Side | First run | Resolved run |
| --- | --- | --- | --- | --- |
| B / 2026-01-15 | AMOUNT_MISMATCH | both | 20261231T201612248772Z-a191a67f | 20261231T201612593213Z-880d97b3 |
| D / 2026-01-15 | COUNTERPART_EXCLUDED | source | 20261231T201612248772Z-a191a67f | 20261231T201612593213Z-880d97b3 |
| D / 2026-01-15 | DUPLICATE_KEY | target | 20261231T201612248772Z-a191a67f | 20261231T201612593213Z-880d97b3 |
| C / 2026-01-15 | SOURCE_ONLY | source | 20261231T201612248772Z-a191a67f | 20261231T201612593213Z-880d97b3 |
| F / 2026-01-15 | TARGET_ONLY | target | 20261231T201612248772Z-a191a67f | 20261231T201612593213Z-880d97b3 |

## Input lineage

| Side | Snapshot | SHA-256 |
| --- | --- | --- |
| Source | tests&#92;fixtures&#92;source.csv | 47c87c1fcabf33a5a3fc5b450aa74ebadf78ce62c274ecc9bafa17cad49c33f6 |
| Target | tests&#92;fixtures&#92;target&#95;repaired.csv | 47c87c1fcabf33a5a3fc5b450aa74ebadf78ce62c274ecc9bafa17cad49c33f6 |

Run `20261231T201612593213Z-880d97b3` · Rules 1 · Processing 0.3.0 · 2026-12-31T20:16:12.769865+00:00