# Service Operations & SLA Performance Analytics

An end-to-end SQL Server, Excel and Power BI portfolio project that answers one
operational decision:

> Which team is accumulating backlog, what is driving it, and what should
> management improve first?

All organisations, customers and case records are synthetic. The dataset was
generated deterministically with seed `20260730` and covers 60,000 service cases
from 1 January 2025 to 30 June 2026.

## Decision answer

**Billing Operations is the priority queue, and Payment Verification is the
first process to fix.**

- Billing holds **173 overdue cases** and **NZ$200,450** of current-period
  commercial SLA exposure.
- **172 of those 173 overdue cases (99.4%)** are Payment Verification cases.
- Payment Verification resolution SLA compliance is **51.1%**, its reopen rate
  is **22.2%**, and its P90 active resolution time is **672.7 hours**.
- The evidence supports a four-week process intervention—aged-case triage,
  verification exception rules and single-owner routing—before a broad staffing
  increase.

![Executive dashboard preview](power-bi/previews/executive-overview.png)

![Billing root-cause dashboard preview](power-bi/previews/billing-root-cause.png)

The images above are labelled design previews generated from the same persisted
outputs embedded in the Power BI project. The PBIR definition itself passes the
Microsoft report schema validator with zero errors and zero warnings.

## What this project demonstrates

- Six-table operational source model: cases, customers, teams, interactions,
  effective-dated SLA targets and case status history
- SQL Server ingestion, constraints, indexes and a dimensional star schema
- Multi-table joins, CTEs, `ROW_NUMBER`, `LAG`, `DENSE_RANK` and
  `PERCENTILE_CONT`
- Pause-aware SLA timing derived from case state history
- Backlog, response and resolution SLA, reopen, handoff, tail-latency and
  commercial exposure KPIs
- Formula-driven Excel reconciliation and release controls
- Two-page Power BI Project (`.pbip`) using PBIR and TMDL source formats
- Decision-first analysis that distinguishes a process-control problem from a
  general capacity problem

## Architecture

```mermaid
flowchart LR
    A["Deterministic synthetic source data<br/>6 relational tables"] --> B["SQL Server operational schema<br/>ops"]
    B --> C["Star schema<br/>dw dimensions + facts"]
    C --> D["Reporting views<br/>reporting"]
    D --> E["Power BI<br/>2-page PBIR/TMDL project"]
    D --> F["Excel reconciliation<br/>formula-driven controls"]
    A --> G["Independent Python validation"]
    G --> E
    G --> F
```

The portable Power BI model embeds bounded CSV snapshots so a reviewer can
inspect the project without recreating the database connection. SQL Server
remains the intended warehouse implementation and metric-definition layer.

## Repository guide

| Path | Purpose |
|---|---|
| [`sql/`](sql/) | Source schema, bulk load, star schema, reporting views, analysis queries and database tests |
| [`scripts/`](scripts/) | Deterministic data generation, independent validation and artifact builders |
| [`power-bi/ServiceOperationsSLA.pbip`](power-bi/ServiceOperationsSLA.pbip) | Two-page Power BI Project entry point |
| [`outputs/excel/service_operations_sla_reconciliation.xlsx`](outputs/excel/service_operations_sla_reconciliation.xlsx) | Excel control workbook |
| [`outputs/power_bi/`](outputs/power_bi/) | Bounded report-ready datasets and PBIR validation evidence |
| [`docs/`](docs/) | Project charter, data model, metric dictionary, decision brief and validation notes |

## Reproduce

Python 3.11+ and SQL Server 2019+ are recommended.

```powershell
python -m pip install -r requirements.txt
python scripts/generate_synthetic_data.py
python scripts/validate_outputs.py
```

The raw CSV files are deliberately excluded from Git because they are
deterministically regenerated. To build and test the SQL Server warehouse:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/run_sql.ps1 `
  -ServerInstance ".\SQLEXPRESS"
```

Then open `power-bi/ServiceOperationsSLA.pbip` in a Power BI Desktop version
that supports PBIP, PBIR and TMDL.

## Validation status

| Control | Result |
|---|---:|
| Generator integrity checks | 12 / 12 passed |
| Independent persisted-output checks | 10 / 10 passed |
| Monthly backlog identity | 72 / 72 team-months reconciled |
| PBIR schema validation | 0 errors, 0 warnings |
| SQL Server execution in this workspace | Pending local service permission |

The SQL build could not be executed in the authoring workspace because the
installed SQLEXPRESS service required Windows administrator rights to start.
The runnable build script and database-level tests are included so this final
environment-dependent check is explicit rather than implied.

## Key documents

- [Decision brief](docs/decision-brief.md)
- [Data model](docs/data-model.md)
- [Metric dictionary](docs/metric-dictionary.md)
- [Reconciliation and validation](docs/reconciliation-and-validation.md)
- [Assumptions and limitations](docs/assumptions-and-limitations.md)
