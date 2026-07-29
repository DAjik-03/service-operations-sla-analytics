# Power BI report specification

Design Brief:

```yaml
report:
  title: Service Operations & SLA Performance Analytics
  audience:
    - Head of Customer Operations
    - Service delivery managers
    - Commercial operations partner
  decision: >
    Identify which team is accumulating sustained backlog, which case type
    drives SLA and commercial exposure, and whether the first intervention
    should target capacity, routing, or process.
  data:
    type: synthetic
    period: 2025-01-01 to 2026-06-30
    operating_window: Apr-Jun 2026 for current performance
    source_of_truth: SQL Server star schema and reporting views
    portable_model: embedded import snapshots generated from the same pipeline
  theme:
    background: "#F5F7FA"
    surface: "#FFFFFF"
    ink: "#0B1F33"
    primary: "#1E5AA8"
    secondary: "#0F766E"
    warning: "#F59E0B"
    bad: "#C2413B"
    good: "#217346"
    font: Segoe UI
  pages:
    - name: Executive Overview
      purpose: >
        Show current SLA health, team-level backlog concentration and trend.
      visuals:
        - multi-value KPI card
        - monthly backlog line chart by team
        - clustered backlog bar chart by team
        - team performance table
    - name: Billing Root Cause
      purpose: >
        Prove that Payment Verification is a process-control problem inside
        Billing Operations and state the first intervention.
      visuals:
        - multi-value KPI card
        - recommendation narrative
        - Billing monthly backlog trend
        - overdue backlog by Billing case type
        - driver evidence table
  interactions:
    default_cross_filtering: true
    slicers: none
    rationale: >
      The portfolio version answers one fixed operating decision clearly;
      additional exploration remains available through the visual context menu.
  accessibility:
    - descriptive visual titles
    - consistent semantic colours
    - no colour-only pass/fail encoding
    - minimum 10pt supporting text
```

## Acceptance criteria

- Exactly two reader-facing pages.
- Every page contains data-bound visuals, a descriptive title and a purpose line.
- Page 1 exposes open backlog, overdue backlog, response SLA, resolution SLA and
  commercial exposure.
- Page 2 makes Payment Verification identifiable as the dominant Billing driver.
- The report opens as a Power BI Project (`.pbip`) and passes the Microsoft
  `powerbi-report-author validate` command.
- The PBIR definition passes the Microsoft schema validator; repository preview
  images are labelled as design previews and generated from the same persisted
  outputs. Desktop-rendered screenshots are added only after a compatible local
  Power BI Desktop bridge is available.
- All visible numbers reconcile to the persisted CSV outputs and Excel control file.
