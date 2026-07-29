# SQL Server build

Run the warehouse build from the project root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sql.ps1 `
  -ServerInstance ".\SQLEXPRESS"
```

The runner replaces the CSV path variables, executes batches in order and uses
integrated security.

| Script | Purpose |
|---|---|
| `00_create_database.sql` | Recreate the portfolio database |
| `01_source_schema.sql` | Create six constrained operational tables |
| `02_load_source_data.sql` | Bulk-load deterministic CSVs through staging |
| `03_build_star_schema.sql` | Create dimensions and lifecycle, interaction and backlog facts |
| `04_reporting_views.sql` | Publish Power BI and reconciliation-ready views |
| `05_analysis_queries.sql` | Answer operational questions using CTEs and window functions |
| `06_validation_tests.sql` | Persist tests and fail the build on any exception |
| `run_all.sql` | SQLCMD-compatible orchestration alternative |

The reporting views derive the latest three-calendar-month window from the
warehouse date dimension. SLA policy joins use segment, priority and the
effective date range valid at case open.
