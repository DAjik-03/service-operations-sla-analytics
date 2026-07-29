USE ServiceOperationsAnalytics;
GO

/*
Decision question:
Which team is accumulating backlog, which work type drives the exposure,
and should the first intervention target capacity, routing, or process?
*/

/* 1. Backlog trajectory with a seven-day moving average and cumulative growth. */
WITH daily AS
(
    SELECT
        snapshot_date,
        team_id,
        team_name,
        open_backlog,
        overdue_backlog,
        potential_credit_exposure_nzd
    FROM reporting.vw_backlog_daily_summary
)
SELECT
    snapshot_date,
    team_id,
    team_name,
    open_backlog,
    overdue_backlog,
    potential_credit_exposure_nzd,
    AVG(CAST(open_backlog AS decimal(18,2))) OVER
    (
        PARTITION BY team_id
        ORDER BY snapshot_date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS backlog_7d_average,
    open_backlog
        - FIRST_VALUE(open_backlog) OVER
          (
              PARTITION BY team_id
              ORDER BY snapshot_date
              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
          ) AS cumulative_backlog_growth
FROM daily
ORDER BY
    snapshot_date,
    team_id;
GO

/* 2. Rank teams by an auditable operational risk score. */
WITH scored AS
(
    SELECT
        team_id,
        team_name,
        resolution_sla_compliance,
        reopen_rate,
        open_backlog,
        overdue_backlog,
        commercial_exposure_nzd,
        CAST(overdue_backlog AS decimal(18,6))
            / NULLIF(open_backlog, 0) AS overdue_share,
        0.40 * (1.0 - resolution_sla_compliance)
          + 0.25 * reopen_rate
          + 0.20 *
            (
                CAST(overdue_backlog AS decimal(18,6))
                / NULLIF(open_backlog, 0)
            )
          + 0.15 *
            (
                CAST(commercial_exposure_nzd AS decimal(18,6))
                / NULLIF(MAX(commercial_exposure_nzd) OVER (), 0)
            ) AS operational_risk_score
    FROM reporting.vw_team_performance_90d
)
SELECT
    DENSE_RANK() OVER
    (
        ORDER BY operational_risk_score DESC
    ) AS risk_rank,
    team_id,
    team_name,
    resolution_sla_compliance,
    reopen_rate,
    open_backlog,
    overdue_backlog,
    overdue_share,
    commercial_exposure_nzd,
    operational_risk_score
FROM scored
ORDER BY
    risk_rank,
    team_id;
GO

/* 3. Identify case-type drivers inside the highest-risk team. */
WITH ranked_teams AS
(
    SELECT
        team_id,
        team_name,
        DENSE_RANK() OVER
        (
            ORDER BY
                commercial_exposure_nzd DESC,
                overdue_backlog DESC
        ) AS team_risk_rank
    FROM reporting.vw_team_performance_90d
),
driver_scores AS
(
    SELECT
        d.team_id,
        d.team_name,
        d.case_type,
        d.cases,
        d.open_cases,
        d.overdue_open_cases,
        d.resolution_sla_compliance,
        d.reopen_rate,
        d.handoff_rate,
        d.stalled_process_rate,
        d.p90_resolution_hours,
        d.commercial_exposure_nzd,
        DENSE_RANK() OVER
        (
            PARTITION BY d.team_id
            ORDER BY
                d.overdue_open_cases DESC,
                d.commercial_exposure_nzd DESC
        ) AS driver_rank
    FROM reporting.vw_driver_breakdown d
    JOIN ranked_teams t
      ON t.team_id = d.team_id
     AND t.team_risk_rank = 1
)
SELECT
    team_name,
    driver_rank,
    case_type,
    cases,
    open_cases,
    overdue_open_cases,
    resolution_sla_compliance,
    reopen_rate,
    handoff_rate,
    stalled_process_rate,
    p90_resolution_hours,
    commercial_exposure_nzd
FROM driver_scores
WHERE driver_rank <= 5
ORDER BY
    driver_rank,
    case_type;
GO

/* 4. Compare the process-shock period with the preceding baseline. */
WITH monthly AS
(
    SELECT
        [month],
        team_name,
        ending_backlog,
        resolution_sla_compliance,
        reopen_rate,
        p90_active_resolution_hours,
        CASE
            WHEN [month] < '2026-02-01' THEN 'Pre-change'
            ELSE 'Verification change'
        END AS operating_period
    FROM reporting.vw_monthly_operations
    WHERE team_name = 'Billing Operations'
      AND [month] >= '2025-08-01'
),
period_summary AS
(
    SELECT
        operating_period,
        AVG(CAST(ending_backlog AS decimal(18,2))) AS average_ending_backlog,
        AVG(resolution_sla_compliance) AS resolution_sla_compliance,
        AVG(reopen_rate) AS reopen_rate,
        AVG(p90_active_resolution_hours) AS p90_resolution_hours
    FROM monthly
    GROUP BY operating_period
)
SELECT
    operating_period,
    average_ending_backlog,
    resolution_sla_compliance,
    reopen_rate,
    p90_resolution_hours,
    average_ending_backlog
        - LAG(average_ending_backlog) OVER
          (ORDER BY CASE operating_period
                        WHEN 'Pre-change' THEN 1
                        ELSE 2
                    END) AS backlog_change_vs_baseline
FROM period_summary
ORDER BY
    CASE operating_period
        WHEN 'Pre-change' THEN 1
        ELSE 2
    END;
GO

/* 5. Case-level trace for overdue Payment Verification work. */
WITH ranked_cases AS
(
    SELECT
        f.case_id,
        t.team_name,
        ct.case_type,
        p.priority,
        f.opened_at,
        f.current_status,
        f.active_resolution_minutes / 60.0 AS active_age_hours,
        f.resolution_target_minutes / 60.0 AS resolution_target_hours,
        f.handoff_count,
        f.reopened_flag,
        f.open_credit_exposure_nzd,
        ROW_NUMBER() OVER
        (
            PARTITION BY t.team_name, ct.case_type
            ORDER BY
                f.active_resolution_minutes DESC,
                f.case_id
        ) AS age_rank
    FROM dw.fact_case_lifecycle f
    JOIN dw.dim_team t
      ON t.team_key = f.resolution_team_key
    JOIN dw.dim_case_type ct
      ON ct.case_type_key = f.case_type_key
    JOIN dw.dim_priority p
      ON p.priority_key = f.priority_key
    WHERE f.open_overdue_flag = 1
      AND t.team_name = 'Billing Operations'
      AND ct.case_type = 'Payment Verification'
)
SELECT
    case_id,
    team_name,
    case_type,
    priority,
    opened_at,
    current_status,
    active_age_hours,
    resolution_target_hours,
    handoff_count,
    reopened_flag,
    open_credit_exposure_nzd
FROM ranked_cases
WHERE age_rank <= 25
ORDER BY age_rank;
GO

/*
Interpretation rule:
- Capacity issue: intake rises while resolution time and rework remain stable.
- Routing issue: handoffs rise and delay is distributed across case types.
- Process issue: one case type shows a step-change, high stalled share,
  high reopen rate, and a long p90. The synthetic scenario is designed so
  Payment Verification meets the process-issue pattern after 2026-02-01.
*/
