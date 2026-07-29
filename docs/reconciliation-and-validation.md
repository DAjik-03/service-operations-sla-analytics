# Reconciliation and validation

## Control layers

1. **Generator checks** validate primary keys, foreign keys, timestamp order,
   bounded flags, date coverage and the team-month backlog identity before
   outputs are released.
2. **Independent validation** reloads persisted files without importing the
   generator, recomputes selected team KPIs and checks advertised SQL features.
3. **SQL database tests** persist check results and raise an exception if any
   test fails.
4. **Excel controls** expose formula-driven team-month reconciliation,
   team-level KPI comparisons, validation status and metric definitions.
5. **PBIR validation** checks report metadata, pages, visuals and the registered
   theme against Microsoft's report schemas.

## Latest evidence

| Evidence | Result |
|---|---:|
| `outputs/controls/validation_results.csv` | 12 passed, 0 failed |
| `outputs/controls/independent_validation_results.csv` | 10 passed, 0 failed |
| Team-month backlog control | 72 passed, 0 failed |
| `outputs/power_bi/pbir-validation.json` | 0 errors, 0 warnings |

The independent checks confirm:

- 60,000 unique cases and expected source row counts
- no orphan customer, case, team or policy keys in the tested relationships
- one-row-per-case fact grain
- binary metrics remain within `[0, 1]`
- team outputs recalculate to persisted fact-level evidence
- Billing Operations and Payment Verification remain the top decision signals
- the SQL source includes joins, CTEs, window functions and star-schema objects

## Excel workbook

`outputs/excel/service_operations_sla_reconciliation.xlsx` contains:

- Control Summary
- Monthly Reconciliation
- Team KPI Reconciliation
- Validation Log
- Metric Dictionary

The workbook is a control artifact, not a second transformation pipeline. Its
formulas reference the persisted output tables and make mismatches visible.

## Environment-dependent validation

The SQL Server scripts were statically reviewed and the equivalent persisted
outputs were independently recomputed. The installed SQLEXPRESS service in the
authoring workspace could not be started without Windows administrator rights,
so the database build and `THROW`-based tests remain to be rerun on an active
SQL Server instance.
