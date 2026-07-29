# Metric dictionary

| Metric | Definition | Denominator / grain | Current scope |
|---|---|---|---|
| Open backlog | Cases opened by snapshot end and not closed by snapshot end | Count of case-snapshot rows | 30 Jun 2026 |
| Overdue backlog | Open cases whose active resolution minutes exceed their effective SLA target | Open cases | 30 Jun 2026 |
| Response SLA compliance | First human response minutes less than or equal to response target | Cases opened in period with a first response | Apr–Jun 2026 |
| Resolution SLA compliance | Active resolution minutes less than or equal to resolution target | Cases closed in period | Apr–Jun 2026 |
| Reopen rate | Cases with at least one `Reopened` state | Cases opened in period | Apr–Jun 2026 |
| Handoff rate | Cases touched by more than one team | Cases opened in period | Apr–Jun 2026 |
| Median active resolution time | 50th percentile of active resolution hours | Cases closed in period, or opened cases for driver view | Apr–Jun 2026 |
| P90 active resolution time | 90th percentile of active resolution hours | Cases closed in period, or opened cases for driver view | Apr–Jun 2026 |
| Stalled-process rate | Cases with any continuous active state of at least 8,640 minutes | Cases opened in period | Apr–Jun 2026 |
| Resolved credit exposure | Service-credit amount for cases closed outside resolution target | Sum in NZD | Apr–Jun 2026 |
| Potential credit exposure | Service-credit amount for currently open overdue cases | Sum in NZD | 30 Jun 2026 |
| Commercial SLA exposure | Resolved credit exposure plus potential open exposure | Sum in NZD | Apr–Jun 2026 / current |
| Backlog change | Ending backlog minus opening backlog | Team-month | Calendar month |

## Reconciliation identity

For each team and calendar month:

```text
opening backlog + new cases - resolved cases = ending backlog
```

`new cases` follows opened date; `resolved cases` follows closed date. Month-end
backlog is taken from the daily snapshot fact, including the project as-of date
for the final month.
