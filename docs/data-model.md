# Data model

## Operational source model

The source layer preserves the grain and relationships expected from a service
management platform. SLA policies are effective-dated so a case receives the
policy that was valid when it opened.

```mermaid
erDiagram
    CUSTOMERS ||--o{ CASES : raises
    TEAMS ||--o{ CASES : owns
    CASES ||--o{ INTERACTIONS : contains
    TEAMS ||--o{ INTERACTIONS : handles
    CASES ||--o{ CASE_STATE_HISTORY : changes
    TEAMS ||--o{ CASE_STATE_HISTORY : owns
    SLA_TARGETS }o--o{ CASES : "segment + priority + opened date"

    CUSTOMERS {
      string customer_id PK
      string customer_segment
      string region
      decimal monthly_contract_value_nzd
    }
    TEAMS {
      int team_id PK
      string team_name
    }
    CASES {
      string case_id PK
      string customer_id FK
      int initial_team_id FK
      int current_team_id FK
      datetime opened_at
      datetime closed_at
      string priority
      string case_type
      string current_status
    }
    INTERACTIONS {
      bigint interaction_id PK
      string case_id FK
      int team_id FK
      datetime interaction_at
      string interaction_type
      int handling_minutes
    }
    SLA_TARGETS {
      int sla_policy_id PK
      string customer_segment
      string priority
      date effective_from
      date effective_to
    }
    CASE_STATE_HISTORY {
      bigint state_history_id PK
      string case_id FK
      int team_id FK
      string status
      datetime valid_from
      datetime valid_to
    }
```

## Analytical star schema

```mermaid
erDiagram
    DIM_DATE ||--o{ FACT_CASE_LIFECYCLE : opened
    DIM_DATE ||--o{ FACT_CASE_LIFECYCLE : closed
    DIM_CUSTOMER ||--o{ FACT_CASE_LIFECYCLE : customer
    DIM_TEAM ||--o{ FACT_CASE_LIFECYCLE : resolves
    DIM_PRIORITY ||--o{ FACT_CASE_LIFECYCLE : priority
    DIM_CASE_TYPE ||--o{ FACT_CASE_LIFECYCLE : classifies
    DIM_SLA_POLICY ||--o{ FACT_CASE_LIFECYCLE : governs
    FACT_CASE_LIFECYCLE ||--o{ FACT_INTERACTION : contains
    FACT_CASE_LIFECYCLE ||--o{ FACT_BACKLOG_DAILY : snapshots
    DIM_DATE ||--o{ FACT_BACKLOG_DAILY : snapshot
    DIM_TEAM ||--o{ FACT_BACKLOG_DAILY : owns
```

| Table | Grain |
|---|---|
| `dw.fact_case_lifecycle` | One row per case |
| `dw.fact_interaction` | One row per customer or agent interaction |
| `dw.fact_backlog_daily` | One row per open case per day |
| `dw.dim_sla_policy` | One effective-dated segment-priority policy |
| Other dimensions | One row per date, customer, team, priority or case type |

## Modelling choices

- Active resolution time sums only `Open`, `In Progress` and `Reopened`
  intervals. `Waiting on Customer` is excluded from the resolution clock.
- Team performance assigns a case to its resolution/current team for a
  consistent operating-owner view.
- A stalled-process signal is observable rather than synthetic truth: at least
  one uninterrupted active-state interval lasting six days.
- The daily snapshot fact makes historical backlog trends additive within a
  single snapshot date, while avoiding event-time reconstruction in the report.
