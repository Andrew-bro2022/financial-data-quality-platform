# Reconciliation rules and report definitions

## Input contract

Supply two complete UTF-8 CSV snapshots for the same accounting scope and date. A UTF-8
BOM is accepted. Column names are case-sensitive. Order is flexible and additional unique
columns are ignored. A missing file, invalid UTF-8, broken CSV structure, duplicate header,
missing required column, inconsistent row width or empty snapshot produces ERROR.
The reader assigns one-based data record numbers, excluding the header. Quoted multiline
fields occupy one record. SHA-256 covers the exact bytes read, including line endings.

| Required column | Interpretation | Row rule |
| --- | --- | --- |
| `business_date` | Real calendar date in YYYY-MM-DD format equal to the requested day | INVALID_BUSINESS_DATE |
| `transaction_id` | Case-sensitive text with at least one non-whitespace character. Preserve leading zeros and original spacing. | INVALID_TRANSACTION_ID |
| `amount_minor` | ASCII digits with optional leading minus, within signed 64-bit range | INVALID_AMOUNT |
| `currency` | CAD or USD | INVALID_CURRENCY |
| `status` | POSTED or REVERSED | INVALID_STATUS |

The key is the pair of calendar date and transaction ID. A valid date on the wrong
day remains identifiable under its actual date. A missing or malformed date or blank ID
leaves the row unkeyed. Such records are counted by side and data row, and any one
causes FAIL. Missing fields never acquire a default transaction value. A reversed
transaction already carries its sign. Decimal points, plus signs, scientific notation
and surrounding whitespace invalidate an amount.

Rule version 2 treats Unicode White_Space characters as whitespace in transaction IDs.
Published examples retain their original rule version and batch identity.

## Isolation and comparison

[Quality SQL](../dbt/models/quality/classified.sql) counts keys on each side before removing
any row. Each occurrence of a repeated key receives DUPLICATE_KEY, including rows that
also fail a field rule. A defect on a known key removes all its records on both sides.
An otherwise valid counterpart receives COUNTERPART_EXCLUDED. The quarantine file
joins multiple reasons on one record with a vertical bar.

[Comparison SQL](../dbt/models/reconciliation/comparison.sql) full outer joins the remaining keys.
Presence comes from input references. A zero amount is a present value.

| Rule | Condition | Delta in minor units |
| --- | --- | --- |
| SOURCE_ONLY | Target absent | Negative of the source amount |
| TARGET_ONLY | Source absent | Target amount |
| CURRENCY_MISMATCH | Both present, different currencies | Null |
| STATUS_MISMATCH | Both present, different statuses | Target minus source when currencies agree |
| AMOUNT_MISMATCH | Both present, same currency, unequal amounts | Target minus source |

A cross-currency pair has no meaningful amount comparison. Each side contributes only
to its own currency. Status remains independently testable. Quarantined records have
no delta. In the CSV, a blank row reference identifies an absent side for that rule hit.
For isolated keys, use the key to find all related raw rows in quarantine.

## Reading controls

- `controls` groups by side and currency. Raw rows must equal comparable plus quarantined
  rows. The same equality must hold for amounts that parse and have a supported currency.
  A null currency bucket carries counts only. `unsummable_rows` counts each excluded
  monetary observation once, including records with both defects.
- `totals_minor` reports source, target and target-minus-source separately for raw,
  comparable and quarantined amounts in each currency. A subtotal of zero can reflect
  an empty set. Check counts alongside it. DuckDB widens to HUGEINT before subtraction
  and aggregation. Only CLI presentation converts minor units to two decimal places.
- `compared_keys` equals matched plus mismatched keys. A separate [coverage check](../dbt/models/reporting/coverage.sql)
  verifies one appearance of each comparable input reference and uniqueness of joined keys.
  Any failed processing control yields ERROR.
- `exception_keys` counts distinct identifiable keys across quality and comparison rules.
  `unkeyed_rows` counts additional records, with side totals in `unkeyed_rows_by_side`.
  `rule_hits` counts individual findings. One key may have several hits carrying the
  same delta. Use the summary for totals. Summing the exceptions file can double-count.
- Each run includes a UTC timestamp, ID, rule version and status. Completed comparisons
  include the input hashes. An ERROR summary records the reason when output is writable.
  A retry of a failed execution gets a new run ID. A replay of an existing PASS or
  FAIL references its original report. See [audit and recovery](recovery.md).
