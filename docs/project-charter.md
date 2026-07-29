# Project charter

## Business context

A fictional B2B service organisation operates four support teams under
segment- and priority-specific response and resolution targets. Management can
see headline service levels but cannot tell whether rising backlog is broad,
team-specific or caused by one failing workflow.

## Decision to support

Identify the team accumulating sustained backlog, isolate the case type driving
SLA and commercial exposure, and choose the first intervention:

1. add capacity;
2. change routing or ownership; or
3. repair a process control.

## Audience

- Head of Customer Operations
- Service delivery managers
- Commercial operations partner

## Scope

- Data period: 1 January 2025 to 30 June 2026
- Current performance window: 1 April to 30 June 2026
- Current backlog snapshot: 30 June 2026 at 23:59:59 NZST
- Source model: six relational operational tables
- Analytical model: conformed dimensions, case lifecycle fact, interaction fact
  and daily backlog snapshot fact

## Deliverables

- SQL Server build and analysis scripts
- Excel reconciliation workbook
- Two-page Power BI Project
- Metric dictionary, data-model documentation and one-page decision brief
- Automated generation and independent release checks

## Success criteria

- The backlog identity holds for every team-month:
  `opening backlog + new cases - resolved cases = ending backlog`.
- All percentages have an explicit denominator and time window.
- Effective-dated SLA targets are joined using customer segment, priority and
  case-open date.
- The decision recommendation is traceable from headline KPI to team and case
  type.
- Synthetic data is clearly disclosed everywhere a reviewer could mistake it
  for client or employer data.
