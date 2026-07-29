USE ServiceOperationsAnalytics;
GO

DROP TABLE IF EXISTS audit.validation_results;
GO

CREATE TABLE audit.validation_results
(
    validation_id    int IDENTITY(1,1) NOT NULL,
    check_name       varchar(100)      NOT NULL,
    check_status     varchar(10)       NOT NULL,
    observed_value   varchar(100)      NOT NULL,
    expected_value   varchar(100)      NOT NULL,
    checked_at       datetime2(0)      NOT NULL
        CONSTRAINT DF_audit_validation_checked_at DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_audit_validation_results
        PRIMARY KEY CLUSTERED (validation_id),
    CONSTRAINT CK_audit_validation_status
        CHECK (check_status IN ('PASS', 'FAIL'))
);
GO

/* 1. Source primary-key grain. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'case_primary_key',
    CASE WHEN COUNT_BIG(*) = COUNT_BIG(DISTINCT case_id)
         THEN 'PASS' ELSE 'FAIL' END,
    CONCAT(COUNT_BIG(*), ' rows / ', COUNT_BIG(DISTINCT case_id), ' distinct'),
    'row count equals distinct case_id'
FROM ops.cases;

/* 2. Child records all join to their parent case. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'case_child_join_integrity',
    CASE WHEN x.orphan_rows = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(x.orphan_rows AS varchar(100)),
    '0 orphan rows'
FROM
(
    SELECT
        (SELECT COUNT_BIG(*)
         FROM ops.interactions i
         LEFT JOIN ops.cases c ON c.case_id = i.case_id
         WHERE c.case_id IS NULL)
        +
        (SELECT COUNT_BIG(*)
         FROM ops.case_state_history h
         LEFT JOIN ops.cases c ON c.case_id = h.case_id
         WHERE c.case_id IS NULL) AS orphan_rows
) x;

/* 3. Every case has at least one state-history record. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'state_history_coverage',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 cases without history'
FROM ops.cases c
WHERE NOT EXISTS
(
    SELECT 1
    FROM ops.case_state_history h
    WHERE h.case_id = c.case_id
);

/* 4. Effective-dated state records are contiguous and non-overlapping. */
WITH sequenced AS
(
    SELECT
        case_id,
        valid_from,
        valid_to,
        LAG(valid_to) OVER
        (
            PARTITION BY case_id
            ORDER BY valid_from, state_history_id
        ) AS previous_valid_to,
        ROW_NUMBER() OVER
        (
            PARTITION BY case_id
            ORDER BY valid_from, state_history_id
        ) AS state_sequence
    FROM ops.case_state_history
),
exceptions AS
(
    SELECT *
    FROM sequenced
    WHERE state_sequence > 1
      AND
      (
          previous_valid_to IS NULL
          OR previous_valid_to <> valid_from
      )
)
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'state_history_continuity',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 gaps or overlaps'
FROM exceptions;

/* 5. First response excludes automated acknowledgement interactions. */
WITH expected AS
(
    SELECT
        case_id,
        MIN(interaction_at) AS expected_first_agent_response_at
    FROM ops.interactions
    WHERE interaction_type = 'Agent Response'
    GROUP BY case_id
),
exceptions AS
(
    SELECT f.case_id
    FROM dw.fact_case_lifecycle f
    LEFT JOIN expected e
      ON e.case_id = f.case_id
    WHERE
        f.first_agent_response_at <> e.expected_first_agent_response_at
        OR
        (
            f.first_agent_response_at IS NULL
            AND e.expected_first_agent_response_at IS NOT NULL
        )
        OR
        (
            f.first_agent_response_at IS NOT NULL
            AND e.expected_first_agent_response_at IS NULL
        )
)
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'first_human_response_definition',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 case-level differences'
FROM exceptions;

/* 6. SLA policy join is complete and effective-dated. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'effective_dated_sla_join',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 unmatched or out-of-window policies'
FROM dw.fact_case_lifecycle f
JOIN dw.dim_customer c
  ON c.customer_key = f.customer_key
JOIN dw.dim_priority p
  ON p.priority_key = f.priority_key
LEFT JOIN dw.dim_sla_policy s
  ON s.sla_policy_key = f.sla_policy_key
WHERE s.sla_policy_key IS NULL
   OR c.customer_segment <> s.customer_segment
   OR p.priority <> s.priority
   OR CAST(f.opened_at AS date) NOT BETWEEN s.effective_from AND s.effective_to;

/* 7. Fact grain remains one row per case. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'fact_case_grain',
    CASE WHEN COUNT_BIG(*) = COUNT_BIG(DISTINCT case_id)
              AND COUNT_BIG(*) = (SELECT COUNT_BIG(*) FROM ops.cases)
         THEN 'PASS' ELSE 'FAIL' END,
    CONCAT(COUNT_BIG(*), ' rows / ', COUNT_BIG(DISTINCT case_id), ' distinct'),
    'one row per source case'
FROM dw.fact_case_lifecycle;

/* 8. Closed cases always have a resolution SLA outcome. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'closed_case_sla_outcome',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 closed cases with null outcome'
FROM dw.fact_case_lifecycle
WHERE closed_date_key IS NOT NULL
  AND resolution_sla_met IS NULL;

/* 9. Rates exposed to the dashboard remain in [0,1]. */
WITH rate_exceptions AS
(
    SELECT team_name
    FROM reporting.vw_team_performance_90d
    WHERE response_sla_compliance NOT BETWEEN 0 AND 1
       OR resolution_sla_compliance NOT BETWEEN 0 AND 1
       OR reopen_rate NOT BETWEEN 0 AND 1
       OR handoff_rate NOT BETWEEN 0 AND 1
)
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'dashboard_rates_bounded',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 out-of-range rows'
FROM rate_exceptions;

/* 10. Daily backlog fact has one row per date and open case. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'backlog_daily_grain',
    CASE WHEN COUNT_BIG(*) = COUNT_BIG(DISTINCT
              CONCAT(snapshot_date_key, '|', case_id))
         THEN 'PASS' ELSE 'FAIL' END,
    CONCAT
    (
        COUNT_BIG(*),
        ' rows / ',
        COUNT_BIG(DISTINCT CONCAT(snapshot_date_key, '|', case_id)),
        ' distinct'
    ),
    'one row per snapshot date and case'
FROM dw.fact_backlog_daily;

/* 11. Latest backlog agrees with open lifecycle cases at the as-of point. */
WITH counts AS
(
    SELECT
        (SELECT COUNT_BIG(*)
         FROM dw.fact_backlog_daily
         WHERE snapshot_date_key =
             (SELECT MAX(snapshot_date_key)
              FROM dw.fact_backlog_daily)) AS snapshot_count,
        (SELECT COUNT_BIG(*)
         FROM dw.fact_case_lifecycle
         WHERE closed_date_key IS NULL) AS lifecycle_count
)
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'latest_backlog_reconciliation',
    CASE WHEN snapshot_count = lifecycle_count THEN 'PASS' ELSE 'FAIL' END,
    CONCAT(snapshot_count, ' snapshot / ', lifecycle_count, ' lifecycle'),
    'counts are equal'
FROM counts;

/* 12. Monthly stock-flow identity: opening + new - resolved = ending. */
WITH exceptions AS
(
    SELECT
        [month],
        team_id,
        opening_backlog + new_cases - resolved_cases AS expected_ending_backlog,
        ending_backlog
    FROM reporting.vw_monthly_operations
    WHERE opening_backlog + new_cases - resolved_cases <> ending_backlog
)
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'monthly_backlog_identity',
    CASE WHEN COUNT_BIG(*) = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(COUNT_BIG(*) AS varchar(100)),
    '0 team-month variances'
FROM exceptions;

/* 13. Required reporting views are populated. */
INSERT audit.validation_results
    (check_name, check_status, observed_value, expected_value)
SELECT
    'reporting_views_populated',
    CASE WHEN x.empty_views = 0 THEN 'PASS' ELSE 'FAIL' END,
    CAST(x.empty_views AS varchar(100)),
    '0 empty required views'
FROM
(
    SELECT
        (CASE WHEN EXISTS
             (SELECT 1 FROM reporting.vw_kpi_summary)
              THEN 0 ELSE 1 END)
        +
        (CASE WHEN EXISTS
             (SELECT 1 FROM reporting.vw_team_performance_90d)
              THEN 0 ELSE 1 END)
        +
        (CASE WHEN EXISTS
             (SELECT 1 FROM reporting.vw_driver_breakdown)
              THEN 0 ELSE 1 END)
        +
        (CASE WHEN EXISTS
             (SELECT 1 FROM reporting.vw_backlog_daily_summary)
              THEN 0 ELSE 1 END) AS empty_views
) x;
GO

SELECT
    validation_id,
    check_name,
    check_status,
    observed_value,
    expected_value,
    checked_at
FROM audit.validation_results
ORDER BY validation_id;
GO

IF EXISTS
(
    SELECT 1
    FROM audit.validation_results
    WHERE check_status = 'FAIL'
)
BEGIN
    THROW 51000, 'One or more release validation checks failed.', 1;
END;
GO
