USE ServiceOperationsAnalytics;
GO

/*
Reader-ready semantic views for Power BI and reconciliation.
The reporting window is derived from the latest warehouse date so the views
remain reproducible when the synthetic data as-of date changes.
*/

CREATE OR ALTER VIEW reporting.vw_backlog_daily_summary
AS
SELECT
    d.date_value AS snapshot_date,
    t.team_id,
    t.team_name,
    COUNT_BIG(*) AS open_backlog,
    SUM(CAST(b.overdue_flag AS bigint)) AS overdue_backlog,
    SUM(b.potential_credit_exposure_nzd) AS potential_credit_exposure_nzd
FROM dw.fact_backlog_daily b
JOIN dw.dim_date d
  ON d.date_key = b.snapshot_date_key
JOIN dw.dim_team t
  ON t.team_key = b.team_key
GROUP BY
    d.date_value,
    t.team_id,
    t.team_name;
GO

CREATE OR ALTER VIEW reporting.vw_backlog_aging
AS
WITH latest_snapshot AS
(
    SELECT MAX(snapshot_date_key) AS snapshot_date_key
    FROM dw.fact_backlog_daily
)
SELECT
    d.date_value AS snapshot_date,
    t.team_id,
    t.team_name,
    p.priority,
    b.aging_bucket,
    COUNT_BIG(*) AS open_cases,
    SUM(CAST(b.overdue_flag AS bigint)) AS overdue_cases,
    SUM(b.potential_credit_exposure_nzd) AS potential_credit_exposure_nzd
FROM dw.fact_backlog_daily b
JOIN latest_snapshot l
  ON l.snapshot_date_key = b.snapshot_date_key
JOIN dw.dim_date d
  ON d.date_key = b.snapshot_date_key
JOIN dw.dim_team t
  ON t.team_key = b.team_key
JOIN dw.dim_priority p
  ON p.priority_key = b.priority_key
GROUP BY
    d.date_value,
    t.team_id,
    t.team_name,
    p.priority,
    b.aging_bucket;
GO

CREATE OR ALTER VIEW reporting.vw_monthly_operations
AS
WITH bounds AS
(
    SELECT
        MIN(date_value) AS min_date,
        MAX(date_value) AS max_date
    FROM dw.dim_date
),
months AS
(
    SELECT DISTINCT
        d.month_start,
        EOMONTH(d.month_start) AS month_end
    FROM dw.dim_date d
),
team_months AS
(
    SELECT
        m.month_start,
        m.month_end,
        t.team_key,
        t.team_id,
        t.team_name
    FROM months m
    CROSS JOIN dw.dim_team t
),
opening_backlog AS
(
    SELECT
        tm.month_start,
        tm.team_key,
        COUNT_BIG(b.case_id) AS opening_backlog
    FROM team_months tm
    LEFT JOIN dw.dim_date d
      ON d.date_value = DATEADD(day, -1, tm.month_start)
    LEFT JOIN dw.fact_backlog_daily b
      ON b.snapshot_date_key = d.date_key
     AND b.team_key = tm.team_key
    GROUP BY
        tm.month_start,
        tm.team_key
),
ending_backlog AS
(
    SELECT
        tm.month_start,
        tm.team_key,
        COUNT_BIG(b.case_id) AS ending_backlog
    FROM team_months tm
    JOIN bounds x
      ON 1 = 1
    LEFT JOIN dw.dim_date d
      ON d.date_value =
         CASE
             WHEN tm.month_end > x.max_date THEN x.max_date
             ELSE tm.month_end
         END
    LEFT JOIN dw.fact_backlog_daily b
      ON b.snapshot_date_key = d.date_key
     AND b.team_key = tm.team_key
    GROUP BY
        tm.month_start,
        tm.team_key
),
opened AS
(
    SELECT
        d.month_start,
        f.resolution_team_key AS team_key,
        COUNT_BIG(*) AS new_cases,
        AVG(CAST(f.response_sla_met AS decimal(18,6))) AS response_sla_compliance,
        AVG(CAST(f.reopened_flag AS decimal(18,6))) AS reopen_rate,
        AVG(CASE WHEN f.handoff_count > 0 THEN CAST(1 AS decimal(18,6))
                 ELSE CAST(0 AS decimal(18,6)) END) AS handoff_rate
    FROM dw.fact_case_lifecycle f
    JOIN dw.dim_date d
      ON d.date_key = f.opened_date_key
    GROUP BY
        d.month_start,
        f.resolution_team_key
),
resolved_base AS
(
    SELECT
        d.month_start,
        f.resolution_team_key AS team_key,
        f.case_id,
        f.active_resolution_minutes,
        f.resolution_sla_met,
        f.resolved_credit_exposure_nzd,
        PERCENTILE_CONT(0.5) WITHIN GROUP
            (ORDER BY f.active_resolution_minutes)
            OVER (PARTITION BY d.month_start, f.resolution_team_key) AS p50_minutes,
        PERCENTILE_CONT(0.9) WITHIN GROUP
            (ORDER BY f.active_resolution_minutes)
            OVER (PARTITION BY d.month_start, f.resolution_team_key) AS p90_minutes
    FROM dw.fact_case_lifecycle f
    JOIN dw.dim_date d
      ON d.date_key = f.closed_date_key
    WHERE f.closed_date_key IS NOT NULL
),
resolved AS
(
    SELECT
        month_start,
        team_key,
        COUNT_BIG(*) AS resolved_cases,
        AVG(CAST(resolution_sla_met AS decimal(18,6))) AS resolution_sla_compliance,
        SUM(resolved_credit_exposure_nzd) AS resolved_credit_exposure_nzd,
        MAX(p50_minutes) / 60.0 AS median_active_resolution_hours,
        MAX(p90_minutes) / 60.0 AS p90_active_resolution_hours
    FROM resolved_base
    GROUP BY
        month_start,
        team_key
)
SELECT
    tm.month_start AS [month],
    tm.team_id,
    tm.team_name,
    COALESCE(ob.opening_backlog, 0) AS opening_backlog,
    COALESCE(o.new_cases, 0) AS new_cases,
    COALESCE(r.resolved_cases, 0) AS resolved_cases,
    COALESCE(eb.ending_backlog, 0) AS ending_backlog,
    COALESCE(eb.ending_backlog, 0) - COALESCE(ob.opening_backlog, 0) AS backlog_change,
    o.response_sla_compliance,
    r.resolution_sla_compliance,
    o.reopen_rate,
    o.handoff_rate,
    COALESCE(r.resolved_credit_exposure_nzd, 0) AS resolved_credit_exposure_nzd,
    r.median_active_resolution_hours,
    r.p90_active_resolution_hours
FROM team_months tm
LEFT JOIN opening_backlog ob
  ON ob.month_start = tm.month_start
 AND ob.team_key = tm.team_key
LEFT JOIN ending_backlog eb
  ON eb.month_start = tm.month_start
 AND eb.team_key = tm.team_key
LEFT JOIN opened o
  ON o.month_start = tm.month_start
 AND o.team_key = tm.team_key
LEFT JOIN resolved r
  ON r.month_start = tm.month_start
 AND r.team_key = tm.team_key;
GO

CREATE OR ALTER VIEW reporting.vw_team_performance_90d
AS
WITH date_bounds AS
(
    SELECT
        MAX(date_value) AS as_of_date,
        DATEADD
        (
            month,
            DATEDIFF(month, 0, MAX(date_value)) - 2,
            0
        ) AS period_start
    FROM dw.dim_date
),
opened AS
(
    SELECT
        f.resolution_team_key AS team_key,
        COUNT_BIG(*) AS new_cases,
        AVG(CAST(f.response_sla_met AS decimal(18,6))) AS response_sla_compliance,
        AVG(CAST(f.reopened_flag AS decimal(18,6))) AS reopen_rate,
        AVG(CASE WHEN f.handoff_count > 0 THEN CAST(1 AS decimal(18,6))
                 ELSE CAST(0 AS decimal(18,6)) END) AS handoff_rate,
        AVG(CAST(f.csat_score AS decimal(18,6))) AS average_csat
    FROM dw.fact_case_lifecycle f
    CROSS JOIN date_bounds b
    WHERE f.opened_at >= b.period_start
      AND f.opened_at < DATEADD(day, 1, b.as_of_date)
    GROUP BY
        f.resolution_team_key
),
resolved_base AS
(
    SELECT
        f.resolution_team_key AS team_key,
        f.case_id,
        f.active_resolution_minutes,
        f.resolution_sla_met,
        f.resolved_credit_exposure_nzd,
        PERCENTILE_CONT(0.5) WITHIN GROUP
            (ORDER BY f.active_resolution_minutes)
            OVER (PARTITION BY f.resolution_team_key) AS p50_minutes,
        PERCENTILE_CONT(0.9) WITHIN GROUP
            (ORDER BY f.active_resolution_minutes)
            OVER (PARTITION BY f.resolution_team_key) AS p90_minutes
    FROM dw.fact_case_lifecycle f
    CROSS JOIN date_bounds b
    WHERE f.closed_at >= b.period_start
      AND f.closed_at < DATEADD(day, 1, b.as_of_date)
),
resolved AS
(
    SELECT
        team_key,
        COUNT_BIG(*) AS resolved_cases,
        AVG(CAST(resolution_sla_met AS decimal(18,6))) AS resolution_sla_compliance,
        MAX(p50_minutes) / 60.0 AS median_resolution_hours,
        MAX(p90_minutes) / 60.0 AS p90_resolution_hours,
        SUM(resolved_credit_exposure_nzd) AS resolved_credit_exposure_nzd
    FROM resolved_base
    GROUP BY team_key
),
latest_backlog AS
(
    SELECT
        b.team_key,
        COUNT_BIG(*) AS open_backlog,
        SUM(CAST(b.overdue_flag AS bigint)) AS overdue_backlog,
        SUM(b.potential_credit_exposure_nzd) AS potential_credit_exposure_nzd
    FROM dw.fact_backlog_daily b
    WHERE b.snapshot_date_key =
        (SELECT MAX(snapshot_date_key) FROM dw.fact_backlog_daily)
    GROUP BY b.team_key
)
SELECT
    t.team_id,
    t.team_name,
    COALESCE(o.new_cases, 0) AS new_cases,
    COALESCE(r.resolved_cases, 0) AS resolved_cases,
    o.response_sla_compliance,
    r.resolution_sla_compliance,
    r.median_resolution_hours,
    r.p90_resolution_hours,
    o.reopen_rate,
    o.handoff_rate,
    COALESCE(b.open_backlog, 0) AS open_backlog,
    COALESCE(b.overdue_backlog, 0) AS overdue_backlog,
    COALESCE(r.resolved_credit_exposure_nzd, 0) AS resolved_credit_exposure_nzd,
    COALESCE(b.potential_credit_exposure_nzd, 0) AS potential_credit_exposure_nzd,
    o.average_csat,
    COALESCE(r.resolved_credit_exposure_nzd, 0)
        + COALESCE(b.potential_credit_exposure_nzd, 0) AS commercial_exposure_nzd
FROM dw.dim_team t
LEFT JOIN opened o
  ON o.team_key = t.team_key
LEFT JOIN resolved r
  ON r.team_key = t.team_key
LEFT JOIN latest_backlog b
  ON b.team_key = t.team_key;
GO

CREATE OR ALTER VIEW reporting.vw_driver_breakdown
AS
WITH date_bounds AS
(
    SELECT
        MAX(date_value) AS as_of_date,
        DATEADD
        (
            month,
            DATEDIFF(month, 0, MAX(date_value)) - 2,
            0
        ) AS period_start
    FROM dw.dim_date
),
case_distribution AS
(
    SELECT
        f.resolution_team_key AS team_key,
        f.case_type_key,
        f.case_id,
        f.active_resolution_minutes,
        PERCENTILE_CONT(0.5) WITHIN GROUP
            (ORDER BY f.active_resolution_minutes)
            OVER
            (
                PARTITION BY
                    f.resolution_team_key,
                    f.case_type_key
            ) AS p50_minutes,
        PERCENTILE_CONT(0.9) WITHIN GROUP
            (ORDER BY f.active_resolution_minutes)
            OVER
            (
                PARTITION BY
                    f.resolution_team_key,
                    f.case_type_key
            ) AS p90_minutes
    FROM dw.fact_case_lifecycle f
    CROSS JOIN date_bounds b
    WHERE f.opened_at >= b.period_start
      AND f.opened_at < DATEADD(day, 1, b.as_of_date)
),
case_percentiles AS
(
    SELECT
        team_key,
        case_type_key,
        MAX(p50_minutes) / 60.0 AS median_resolution_hours,
        MAX(p90_minutes) / 60.0 AS p90_resolution_hours
    FROM case_distribution
    GROUP BY
        team_key,
        case_type_key
),
case_metrics AS
(
    SELECT
        f.resolution_team_key AS team_key,
        f.case_type_key,
        COUNT_BIG(*) AS cases,
        SUM(CASE WHEN f.closed_date_key IS NULL THEN 1 ELSE 0 END) AS open_cases,
        SUM(CAST(f.open_overdue_flag AS bigint)) AS overdue_open_cases,
        AVG(CAST(f.response_sla_met AS decimal(18,6))) AS response_sla_compliance,
        AVG(CAST(f.resolution_sla_met AS decimal(18,6))) AS resolution_sla_compliance,
        AVG(CAST(f.reopened_flag AS decimal(18,6))) AS reopen_rate,
        AVG(CASE WHEN f.handoff_count > 0 THEN CAST(1 AS decimal(18,6))
                 ELSE CAST(0 AS decimal(18,6)) END) AS handoff_rate,
        AVG(CAST(f.stalled_process_flag AS decimal(18,6))) AS stalled_process_rate,
        SUM(f.resolved_credit_exposure_nzd) AS resolved_credit_exposure_nzd,
        SUM(f.open_credit_exposure_nzd) AS potential_credit_exposure_nzd
    FROM dw.fact_case_lifecycle f
    CROSS JOIN date_bounds b
    WHERE f.opened_at >= b.period_start
      AND f.opened_at < DATEADD(day, 1, b.as_of_date)
    GROUP BY
        f.resolution_team_key,
        f.case_type_key
)
SELECT
    t.team_id,
    t.team_name,
    ct.case_type,
    m.cases,
    m.open_cases,
    m.overdue_open_cases,
    m.response_sla_compliance,
    m.resolution_sla_compliance,
    m.reopen_rate,
    m.handoff_rate,
    m.stalled_process_rate,
    p.median_resolution_hours,
    p.p90_resolution_hours,
    m.resolved_credit_exposure_nzd,
    m.potential_credit_exposure_nzd,
    m.resolved_credit_exposure_nzd
        + m.potential_credit_exposure_nzd AS commercial_exposure_nzd
FROM case_metrics m
JOIN dw.dim_team t
  ON t.team_key = m.team_key
JOIN dw.dim_case_type ct
  ON ct.case_type_key = m.case_type_key
LEFT JOIN case_percentiles p
  ON p.team_key = m.team_key
 AND p.case_type_key = m.case_type_key;
GO

CREATE OR ALTER VIEW reporting.vw_kpi_summary
AS
WITH team_rollup AS
(
    SELECT *
    FROM reporting.vw_team_performance_90d
),
weighted AS
(
    SELECT
        SUM(CAST(new_cases AS decimal(18,6))) AS new_cases,
        SUM(CAST(resolved_cases AS decimal(18,6))) AS resolved_cases,
        SUM(response_sla_compliance * new_cases)
            / NULLIF(SUM(new_cases), 0) AS response_sla_compliance,
        SUM(resolution_sla_compliance * resolved_cases)
            / NULLIF(SUM(resolved_cases), 0) AS resolution_sla_compliance,
        SUM(reopen_rate * new_cases)
            / NULLIF(SUM(new_cases), 0) AS reopen_rate,
        SUM(handoff_rate * new_cases)
            / NULLIF(SUM(new_cases), 0) AS handoff_rate,
        SUM(open_backlog) AS open_backlog,
        SUM(overdue_backlog) AS overdue_backlog,
        SUM(commercial_exposure_nzd) AS commercial_exposure_nzd
    FROM team_rollup
)
SELECT
    'Response SLA compliance' AS metric,
    CAST(response_sla_compliance AS decimal(18,6)) AS value,
    'rate' AS unit,
    'Cases opened in latest three calendar months' AS scope
FROM weighted
UNION ALL
SELECT
    'Resolution SLA compliance',
    CAST(resolution_sla_compliance AS decimal(18,6)),
    'rate',
    'Cases closed in latest three calendar months'
FROM weighted
UNION ALL
SELECT
    'Reopen rate',
    CAST(reopen_rate AS decimal(18,6)),
    'rate',
    'Cases opened in latest three calendar months'
FROM weighted
UNION ALL
SELECT
    'Handoff rate',
    CAST(handoff_rate AS decimal(18,6)),
    'rate',
    'Cases opened in latest three calendar months'
FROM weighted
UNION ALL
SELECT
    'Open backlog',
    CAST(open_backlog AS decimal(18,6)),
    'cases',
    'Latest daily snapshot'
FROM weighted
UNION ALL
SELECT
    'Overdue backlog',
    CAST(overdue_backlog AS decimal(18,6)),
    'cases',
    'Latest daily snapshot'
FROM weighted
UNION ALL
SELECT
    'Commercial SLA exposure',
    CAST(commercial_exposure_nzd AS decimal(18,6)),
    'NZD',
    'Resolved misses in latest three months plus current overdue exposure'
FROM weighted;
GO
