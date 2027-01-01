# Model lineage and migration evidence

The CSV loader reads both snapshots as strings and assigns the input side, file and
one-based record number. It supplies two relations to the [dbt project](../dbt/).
`raw` contains every record. `request_context` supplies the requested day and batch ID.
Each warehouse build uses a new DuckDB file, so input revisions cannot mix.

```mermaid
flowchart TD
    R[(raw)] --> S[staged]
    D[(request_context)] --> S
    S --> Q[classified]
    Q --> X[quarantine]
    Q --> C[comparable]
    C --> J[comparison]
    X --> E[exceptions]
    J --> E
    R --> V[exception_evidence]
    E --> V
    S --> T[controls]
    C --> T
    X --> T
    J --> K[coverage]
    C --> K
    J --> M[metrics]
    X --> M
    E --> M
    D --> B[bi_batch]
    M --> B
    B --> BC[bi_controls]
    T --> BC
    B --> BJ[bi_transactions]
    J --> BJ
    B --> BE[bi_findings]
    V --> BE
```

## Execution paths

- **Operational reconciliation** uses [a small Jinja adapter](../src/financial_dq/models.py)
  to resolve the model files' `ref` and `source` calls to names in one private DuckDB
  connection. Python binds input values separately. This path runs business checks,
  writes diagnostics, records attempts and manages replay.
- **Analytics build** invokes the installed dbt CLI, which resolves model dependencies,
  materializes six tables and eight views, and runs the [schema tests](../dbt/models/schema.yml)
  and [SQL assertions](../dbt/tests/). Only a successful build exposes the Power BI directory.
  The CLI's publication history is independent of this analytical export. Use the same date,
  snapshot bytes and versions to join the analytical batch ID to the operational identity.

The shared model files use only standard Jinja calls supported by both paths.
Keep the operational materialization order in sync when adding a dependency.
A build writes `target/manifest.json` for the dependency graph and `target/run_results.json`
for individual node outcomes under the printed directory. The checks include key uniqueness,
required fields on eligible rows, supported currencies, side-specific lineage, amount and
row conservation, and join coverage. Deliberate business exceptions are test data.

## Migration gate

Before changing the SQL, the stage 4 runner produced three frozen outputs for the
[failed](../tests/fixtures/baseline_failed.json), [repaired](../tests/fixtures/baseline_repaired.json)
and [mixed](../tests/fixtures/baseline_mixed.json) inputs. The original
[hand-calculated oracle](../tests/fixtures/expected.json) remains independent of these
regression snapshots.

```powershell
python -m pytest tests/test_parity.py -q
```

The [six comparisons](../tests/test_parity.py) check both execution paths against those
outputs. They compare typed classification and rules by input record, every joined row,
all exception references and signed deltas, every side/currency control and key counts.
The mixed fixture covers duplicate defects, missing IDs, currency and status differences,
leading zeros and a delta beyond 64-bit range. Changes to these expectations require a
review of the rule contract before accepting a new baseline.
