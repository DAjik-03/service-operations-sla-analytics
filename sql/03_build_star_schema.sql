USE ServiceOperationsAnalytics;
GO

DECLARE @AsOf datetime2(0) = '2026-06-30 23:59:59';

DROP TABLE IF EXISTS dw.fact_backlog_daily;
DROP TABLE IF EXISTS dw.fact_interaction;
DROP TABLE IF EXISTS dw.fact_case_lifecycle;
DROP TABLE IF EXISTS dw.dim_sla_policy;
DROP TABLE IF EXISTS dw.dim_case_type;
DROP TABLE IF EXISTS dw.dim_priority;
DROP TABLE IF EXISTS dw.dim_team;
DROP TABLE IF EXISTS dw.dim_customer;
DROP TABLE IF EXISTS dw.dim_date;
GO

CREATE TABLE dw.dim_date
(
    date_key          int         NOT NULL,
    date_value        date        NOT NULL,
    month_start       date        NOT NULL,
    month_label       char(7)     NOT NULL,
    calendar_year     smallint    NOT NULL,
    month_number      tinyint     NOT NULL,
    quarter_number    tinyint     NOT NULL,
    day_of_week_name  varchar(10) NOT NULL,
    is_weekend        bit         NOT NULL,
    is_month_end      bit         NOT NULL,
    CONSTRAINT PK_dw_dim_date PRIMARY KEY CLUSTERED (date_key),
    CONSTRAINT UQ_dw_dim_date_value UNIQUE (date_value)
);

CREATE TABLE dw.dim_customer
(
    customer_key                 int IDENTITY(1,1) NOT NULL,
    customer_id                  varchar(12)    NOT NULL,
    customer_segment             varchar(20)    NOT NULL,
    region                       varchar(30)    NOT NULL,
    monthly_contract_value_nzd   decimal(12,2)  NOT NULL,
    contract_start_date          date           NOT NULL,
    is_active                    bit            NOT NULL,
    CONSTRAINT PK_dw_dim_customer PRIMARY KEY CLUSTERED (customer_key),
    CONSTRAINT UQ_dw_dim_customer_id UNIQUE (customer_id)
);

CREATE TABLE dw.dim_team
(
    team_key       smallint     NOT NULL,
    team_id        tinyint      NOT NULL,
    team_code      varchar(10)  NOT NULL,
    team_name      varchar(50)  NOT NULL,
    service_scope  varchar(200) NOT NULL,
    reference_fte  smallint     NOT NULL,
    CONSTRAINT PK_dw_dim_team PRIMARY KEY CLUSTERED (team_key),
    CONSTRAINT UQ_dw_dim_team_id UNIQUE (team_id)
);

CREATE TABLE dw.dim_priority
(
    priority_key   tinyint     NOT NULL,
    priority       char(2)     NOT NULL,
    priority_name  varchar(20) NOT NULL,
    sort_order     tinyint     NOT NULL,
    CONSTRAINT PK_dw_dim_priority PRIMARY KEY CLUSTERED (priority_key),
    CONSTRAINT UQ_dw_dim_priority UNIQUE (priority)
);

CREATE TABLE dw.dim_case_type
(
    case_type_key  smallint    IDENTITY(1,1) NOT NULL,
    case_type      varchar(40) NOT NULL,
    service_family varchar(30) NOT NULL,
    CONSTRAINT PK_dw_dim_case_type PRIMARY KEY CLUSTERED (case_type_key),
    CONSTRAINT UQ_dw_dim_case_type UNIQUE (case_type)
);

CREATE TABLE dw.dim_sla_policy
(
    sla_policy_key             smallint      NOT NULL,
    sla_policy_id              smallint      NOT NULL,
    policy_version             varchar(20)   NOT NULL,
    customer_segment           varchar(20)   NOT NULL,
    priority                   char(2)       NOT NULL,
    response_target_minutes    int           NOT NULL,
    resolution_target_minutes  int           NOT NULL,
    service_credit_nzd         decimal(10,2) NOT NULL,
    effective_from             date          NOT NULL,
    effective_to               date          NOT NULL,
    CONSTRAINT PK_dw_dim_sla_policy PRIMARY KEY CLUSTERED (sla_policy_key),
    CONSTRAINT UQ_dw_dim_sla_policy_id UNIQUE (sla_policy_id)
);
GO

DECLARE @StartDate date = '2025-01-01';
DECLARE @EndDate date = '2026-06-30';

WITH date_spine AS
(
    SELECT @StartDate AS date_value
    UNION ALL
    SELECT DATEADD(day, 1, date_value)
    FROM date_spine
    WHERE date_value < @EndDate
)
INSERT dw.dim_date
(
    date_key,
    date_value,
    month_start,
    month_label,
    calendar_year,
    month_number,
    quarter_number,
    day_of_week_name,
    is_weekend,
    is_month_end
)
SELECT
    CONVERT(int, CONVERT(char(8), date_value, 112)),
    date_value,
    DATEFROMPARTS(YEAR(date_value), MONTH(date_value), 1),
    CONVERT(char(7), date_value, 126),
    YEAR(date_value),
    MONTH(date_value),
    DATEPART(quarter, date_value),
    DATENAME(weekday, date_value),
    CASE WHEN DATENAME(weekday, date_value) IN ('Saturday', 'Sunday') THEN 1 ELSE 0 END,
    CASE WHEN date_value = EOMONTH(date_value) THEN 1 ELSE 0 END
FROM date_spine
OPTION (MAXRECURSION 1000);

INSERT dw.dim_customer
(
    customer_id,
    customer_segment,
    region,
    monthly_contract_value_nzd,
    contract_start_date,
    is_active
)
SELECT
    customer_id,
    customer_segment,
    region,
    monthly_contract_value_nzd,
    contract_start_date,
    is_active
FROM ops.customers;

INSERT dw.dim_team
(
    team_key,
    team_id,
    team_code,
    team_name,
    service_scope,
    reference_fte
)
SELECT
    team_id,
    team_id,
    team_code,
    team_name,
    service_scope,
    reference_fte
FROM ops.teams;

INSERT dw.dim_priority
(
    priority_key,
    priority,
    priority_name,
    sort_order
)
VALUES
    (1, 'P1', 'Critical', 1),
    (2, 'P2', 'High', 2),
    (3, 'P3', 'Standard', 3),
    (4, 'P4', 'Low', 4);

INSERT dw.dim_case_type(case_type, service_family)
SELECT DISTINCT
    case_type,
    CASE
        WHEN case_type IN ('Access & Login', 'Account Change') THEN 'Customer Care'
        WHEN case_type IN ('Billing Query', 'Payment Verification') THEN 'Billing'
        WHEN case_type IN ('Technical Incident', 'Integration Issue') THEN 'Technical'
        WHEN case_type IN ('Onboarding Setup', 'Data Migration') THEN 'Onboarding'
        ELSE 'Other'
    END
FROM ops.cases;

INSERT dw.dim_sla_policy
(
    sla_policy_key,
    sla_policy_id,
    policy_version,
    customer_segment,
    priority,
    response_target_minutes,
    resolution_target_minutes,
    service_credit_nzd,
    effective_from,
    effective_to
)
SELECT
    sla_policy_id,
    sla_policy_id,
    policy_version,
    customer_segment,
    priority,
    response_target_minutes,
    resolution_target_minutes,
    service_credit_nzd,
    effective_from,
    effective_to
FROM ops.sla_targets;
GO

CREATE TABLE dw.fact_case_lifecycle
(
    case_id                         varchar(20)   NOT NULL,
    opened_date_key                 int           NOT NULL,
    closed_date_key                 int           NULL,
    customer_key                    int           NOT NULL,
    initial_team_key                smallint      NOT NULL,
    resolution_team_key             smallint      NOT NULL,
    priority_key                    tinyint       NOT NULL,
    case_type_key                   smallint      NOT NULL,
    sla_policy_key                  smallint      NOT NULL,
    opened_at                       datetime2(0)  NOT NULL,
    first_agent_response_at         datetime2(0)  NULL,
    final_resolved_at               datetime2(0)  NULL,
    closed_at                       datetime2(0)  NULL,
    channel                         varchar(15)   NOT NULL,
    current_status                  varchar(30)   NOT NULL,
    response_minutes                int           NULL,
    active_resolution_minutes       int           NOT NULL,
    max_active_state_minutes        int           NOT NULL,
    waiting_minutes                 int           NOT NULL,
    interaction_count               int           NOT NULL,
    teams_touched                   tinyint       NOT NULL,
    handoff_count                   tinyint       NOT NULL,
    reopened_flag                   bit           NOT NULL,
    response_target_minutes         int           NOT NULL,
    resolution_target_minutes       int           NOT NULL,
    response_sla_met                bit           NOT NULL,
    resolution_sla_met              bit           NULL,
    open_overdue_flag               bit           NOT NULL,
    stalled_process_flag            bit           NOT NULL,
    resolved_credit_exposure_nzd    decimal(12,2) NOT NULL,
    open_credit_exposure_nzd        decimal(12,2) NOT NULL,
    csat_score                      tinyint       NULL,
    is_escalated                    bit           NOT NULL,
    CONSTRAINT PK_dw_fact_case_lifecycle PRIMARY KEY CLUSTERED (case_id),
    CONSTRAINT FK_fact_case_opened_date
        FOREIGN KEY (opened_date_key) REFERENCES dw.dim_date(date_key),
    CONSTRAINT FK_fact_case_closed_date
        FOREIGN KEY (closed_date_key) REFERENCES dw.dim_date(date_key),
    CONSTRAINT FK_fact_case_customer
        FOREIGN KEY (customer_key) REFERENCES dw.dim_customer(customer_key),
    CONSTRAINT FK_fact_case_initial_team
        FOREIGN KEY (initial_team_key) REFERENCES dw.dim_team(team_key),
    CONSTRAINT FK_fact_case_resolution_team
        FOREIGN KEY (resolution_team_key) REFERENCES dw.dim_team(team_key),
    CONSTRAINT FK_fact_case_priority
        FOREIGN KEY (priority_key) REFERENCES dw.dim_priority(priority_key),
    CONSTRAINT FK_fact_case_type
        FOREIGN KEY (case_type_key) REFERENCES dw.dim_case_type(case_type_key),
    CONSTRAINT FK_fact_case_sla
        FOREIGN KEY (sla_policy_key) REFERENCES dw.dim_sla_policy(sla_policy_key)
);
GO

DECLARE @AsOf datetime2(0) = '2026-06-30 23:59:59';

WITH first_human_response AS
(
    SELECT
        case_id,
        MIN(interaction_at) AS first_agent_response_at
    FROM ops.interactions
    WHERE interaction_type = 'Agent Response'
    GROUP BY case_id
),
interaction_stats AS
(
    SELECT
        case_id,
        COUNT_BIG(*) AS interaction_count
    FROM ops.interactions
    GROUP BY case_id
),
state_stats AS
(
    SELECT
        case_id,
        SUM
        (
            CASE
                WHEN status IN ('Open', 'In Progress', 'Reopened')
                THEN DATEDIFF(minute, valid_from, COALESCE(valid_to, @AsOf))
                ELSE 0
            END
        ) AS active_resolution_minutes,
        MAX
        (
            CASE
                WHEN status IN ('Open', 'In Progress', 'Reopened')
                THEN DATEDIFF(minute, valid_from, COALESCE(valid_to, @AsOf))
                ELSE 0
            END
        ) AS max_active_state_minutes,
        SUM
        (
            CASE
                WHEN status = 'Waiting on Customer'
                THEN DATEDIFF(minute, valid_from, COALESCE(valid_to, @AsOf))
                ELSE 0
            END
        ) AS waiting_minutes,
        COUNT(DISTINCT team_id) AS teams_touched,
        MAX(CASE WHEN status = 'Reopened' THEN 1 ELSE 0 END) AS reopened_flag,
        MAX(CASE WHEN status = 'Resolved' THEN valid_from END) AS final_resolved_at
    FROM ops.case_state_history
    GROUP BY case_id
)
INSERT dw.fact_case_lifecycle
(
    case_id,
    opened_date_key,
    closed_date_key,
    customer_key,
    initial_team_key,
    resolution_team_key,
    priority_key,
    case_type_key,
    sla_policy_key,
    opened_at,
    first_agent_response_at,
    final_resolved_at,
    closed_at,
    channel,
    current_status,
    response_minutes,
    active_resolution_minutes,
    max_active_state_minutes,
    waiting_minutes,
    interaction_count,
    teams_touched,
    handoff_count,
    reopened_flag,
    response_target_minutes,
    resolution_target_minutes,
    response_sla_met,
    resolution_sla_met,
    open_overdue_flag,
    stalled_process_flag,
    resolved_credit_exposure_nzd,
    open_credit_exposure_nzd,
    csat_score,
    is_escalated
)
SELECT
    c.case_id,
    CONVERT(int, CONVERT(char(8), CAST(c.opened_at AS date), 112)),
    CASE
        WHEN c.closed_at IS NOT NULL
        THEN CONVERT(int, CONVERT(char(8), CAST(c.closed_at AS date), 112))
    END,
    dc.customer_key,
    c.initial_team_id,
    c.current_team_id,
    dp.priority_key,
    dct.case_type_key,
    dsp.sla_policy_key,
    c.opened_at,
    fhr.first_agent_response_at,
    CASE WHEN c.closed_at IS NOT NULL THEN ss.final_resolved_at END,
    c.closed_at,
    c.channel,
    c.current_status,
    DATEDIFF(minute, c.opened_at, fhr.first_agent_response_at),
    ss.active_resolution_minutes,
    ss.max_active_state_minutes,
    ss.waiting_minutes,
    CONVERT(int, ist.interaction_count),
    CONVERT(tinyint, ss.teams_touched),
    CONVERT(tinyint, CASE WHEN ss.teams_touched > 0 THEN ss.teams_touched - 1 ELSE 0 END),
    CONVERT(bit, ss.reopened_flag),
    dsp.response_target_minutes,
    dsp.resolution_target_minutes,
    CONVERT
    (
        bit,
        CASE
            WHEN fhr.first_agent_response_at IS NOT NULL
             AND DATEDIFF(minute, c.opened_at, fhr.first_agent_response_at)
                    <= dsp.response_target_minutes
            THEN 1
            ELSE 0
        END
    ),
    CASE
        WHEN c.closed_at IS NULL THEN NULL
        WHEN ss.active_resolution_minutes <= dsp.resolution_target_minutes THEN 1
        ELSE 0
    END,
    CONVERT
    (
        bit,
        CASE
            WHEN c.closed_at IS NULL
             AND ss.active_resolution_minutes > dsp.resolution_target_minutes
            THEN 1
            ELSE 0
        END
    ),
    CONVERT(bit, CASE WHEN ss.max_active_state_minutes >= 6 * 24 * 60 THEN 1 ELSE 0 END),
    CASE
        WHEN c.closed_at IS NOT NULL
         AND ss.active_resolution_minutes > dsp.resolution_target_minutes
        THEN dsp.service_credit_nzd
        ELSE 0
    END,
    CASE
        WHEN c.closed_at IS NULL
         AND ss.active_resolution_minutes > dsp.resolution_target_minutes
        THEN dsp.service_credit_nzd
        ELSE 0
    END,
    c.csat_score,
    c.is_escalated
FROM ops.cases c
JOIN dw.dim_customer dc
    ON dc.customer_id = c.customer_id
JOIN dw.dim_priority dp
    ON dp.priority = c.priority
JOIN dw.dim_case_type dct
    ON dct.case_type = c.case_type
JOIN dw.dim_sla_policy dsp
    ON dsp.customer_segment = dc.customer_segment
   AND dsp.priority = c.priority
   AND CAST(c.opened_at AS date) BETWEEN dsp.effective_from AND dsp.effective_to
JOIN first_human_response fhr
    ON fhr.case_id = c.case_id
JOIN interaction_stats ist
    ON ist.case_id = c.case_id
JOIN state_stats ss
    ON ss.case_id = c.case_id;
GO

CREATE INDEX IX_dw_fact_case_lifecycle_team_opened
    ON dw.fact_case_lifecycle(resolution_team_key, opened_date_key)
    INCLUDE
    (
        case_type_key,
        priority_key,
        closed_date_key,
        response_sla_met,
        resolution_sla_met,
        reopened_flag,
        handoff_count
    );

CREATE INDEX IX_dw_fact_case_lifecycle_open_status
    ON dw.fact_case_lifecycle(open_overdue_flag, resolution_team_key)
    INCLUDE
    (
        active_resolution_minutes,
        resolution_target_minutes,
        open_credit_exposure_nzd
    );
GO

CREATE TABLE dw.fact_interaction
(
    interaction_id       bigint       NOT NULL,
    interaction_date_key int          NOT NULL,
    customer_key         int          NOT NULL,
    team_key             smallint     NOT NULL,
    case_id              varchar(20)  NOT NULL,
    interaction_at       datetime2(0) NOT NULL,
    channel              varchar(15)  NOT NULL,
    interaction_type     varchar(40)  NOT NULL,
    handling_minutes     smallint     NOT NULL,
    CONSTRAINT PK_dw_fact_interaction PRIMARY KEY CLUSTERED (interaction_id),
    CONSTRAINT FK_fact_interaction_date
        FOREIGN KEY (interaction_date_key) REFERENCES dw.dim_date(date_key),
    CONSTRAINT FK_fact_interaction_customer
        FOREIGN KEY (customer_key) REFERENCES dw.dim_customer(customer_key),
    CONSTRAINT FK_fact_interaction_team
        FOREIGN KEY (team_key) REFERENCES dw.dim_team(team_key),
    CONSTRAINT FK_fact_interaction_case
        FOREIGN KEY (case_id) REFERENCES dw.fact_case_lifecycle(case_id)
);

INSERT dw.fact_interaction
(
    interaction_id,
    interaction_date_key,
    customer_key,
    team_key,
    case_id,
    interaction_at,
    channel,
    interaction_type,
    handling_minutes
)
SELECT
    i.interaction_id,
    CONVERT(int, CONVERT(char(8), CAST(i.interaction_at AS date), 112)),
    fc.customer_key,
    i.team_id,
    i.case_id,
    i.interaction_at,
    i.channel,
    i.interaction_type,
    i.handling_minutes
FROM ops.interactions i
JOIN dw.fact_case_lifecycle fc
    ON fc.case_id = i.case_id;
GO

CREATE INDEX IX_dw_fact_interaction_case_time
    ON dw.fact_interaction(case_id, interaction_at)
    INCLUDE (team_key, interaction_type, handling_minutes);
GO

CREATE TABLE dw.fact_backlog_daily
(
    snapshot_date_key               int           NOT NULL,
    case_id                         varchar(20)   NOT NULL,
    customer_key                    int           NOT NULL,
    team_key                        smallint      NOT NULL,
    priority_key                    tinyint       NOT NULL,
    case_type_key                   smallint      NOT NULL,
    sla_policy_key                  smallint      NOT NULL,
    active_age_minutes              int           NOT NULL,
    aging_bucket                    varchar(15)   NOT NULL,
    overdue_flag                    bit           NOT NULL,
    potential_credit_exposure_nzd   decimal(12,2) NOT NULL,
    CONSTRAINT PK_dw_fact_backlog_daily
        PRIMARY KEY CLUSTERED (snapshot_date_key, case_id),
    CONSTRAINT FK_fact_backlog_date
        FOREIGN KEY (snapshot_date_key) REFERENCES dw.dim_date(date_key),
    CONSTRAINT FK_fact_backlog_case
        FOREIGN KEY (case_id) REFERENCES dw.fact_case_lifecycle(case_id),
    CONSTRAINT FK_fact_backlog_customer
        FOREIGN KEY (customer_key) REFERENCES dw.dim_customer(customer_key),
    CONSTRAINT FK_fact_backlog_team
        FOREIGN KEY (team_key) REFERENCES dw.dim_team(team_key),
    CONSTRAINT FK_fact_backlog_priority
        FOREIGN KEY (priority_key) REFERENCES dw.dim_priority(priority_key),
    CONSTRAINT FK_fact_backlog_case_type
        FOREIGN KEY (case_type_key) REFERENCES dw.dim_case_type(case_type_key),
    CONSTRAINT FK_fact_backlog_sla
        FOREIGN KEY (sla_policy_key) REFERENCES dw.dim_sla_policy(sla_policy_key)
);
GO

DECLARE @AsOf datetime2(0) = '2026-06-30 23:59:59';

WITH open_at_end_of_day AS
(
    SELECT
        d.date_key,
        d.date_value,
        DATEADD(second, -1, DATEADD(day, 1, CAST(d.date_value AS datetime2(0)))) AS end_of_day,
        c.case_id,
        fc.customer_key,
        fc.priority_key,
        fc.case_type_key,
        fc.sla_policy_key,
        dsp.resolution_target_minutes,
        dsp.service_credit_nzd
    FROM dw.dim_date d
    JOIN ops.cases c
        ON c.opened_at <= DATEADD(second, -1, DATEADD(day, 1, CAST(d.date_value AS datetime2(0))))
       AND
       (
           c.closed_at IS NULL
           OR c.closed_at > DATEADD(second, -1, DATEADD(day, 1, CAST(d.date_value AS datetime2(0))))
       )
    JOIN dw.fact_case_lifecycle fc
        ON fc.case_id = c.case_id
    JOIN dw.dim_sla_policy dsp
        ON dsp.sla_policy_key = fc.sla_policy_key
    WHERE d.date_value <= CAST(@AsOf AS date)
)
INSERT dw.fact_backlog_daily
(
    snapshot_date_key,
    case_id,
    customer_key,
    team_key,
    priority_key,
    case_type_key,
    sla_policy_key,
    active_age_minutes,
    aging_bucket,
    overdue_flag,
    potential_credit_exposure_nzd
)
SELECT
    o.date_key,
    o.case_id,
    o.customer_key,
    COALESCE(state_at_eod.team_id, fc.resolution_team_key),
    o.priority_key,
    o.case_type_key,
    o.sla_policy_key,
    active_time.active_age_minutes,
    CASE
        WHEN active_time.active_age_minutes <= 1 * 24 * 60 THEN '0-1 days'
        WHEN active_time.active_age_minutes <= 3 * 24 * 60 THEN '2-3 days'
        WHEN active_time.active_age_minutes <= 7 * 24 * 60 THEN '4-7 days'
        WHEN active_time.active_age_minutes <= 14 * 24 * 60 THEN '8-14 days'
        ELSE '15+ days'
    END,
    CONVERT(bit, CASE WHEN active_time.active_age_minutes > o.resolution_target_minutes THEN 1 ELSE 0 END),
    CASE
        WHEN active_time.active_age_minutes > o.resolution_target_minutes
        THEN o.service_credit_nzd
        ELSE 0
    END
FROM open_at_end_of_day o
JOIN dw.fact_case_lifecycle fc
    ON fc.case_id = o.case_id
OUTER APPLY
(
    SELECT TOP (1)
        sh.team_id
    FROM ops.case_state_history sh
    WHERE sh.case_id = o.case_id
      AND sh.valid_from <= o.end_of_day
      AND (sh.valid_to IS NULL OR sh.valid_to > o.end_of_day)
    ORDER BY sh.valid_from DESC, sh.state_history_id DESC
) state_at_eod
CROSS APPLY
(
    SELECT
        CONVERT
        (
            int,
            COALESCE
            (
                SUM
                (
                    CASE
                        WHEN sh.status IN ('Open', 'In Progress', 'Reopened')
                        THEN DATEDIFF
                        (
                            minute,
                            sh.valid_from,
                            CASE
                                WHEN sh.valid_to IS NULL OR sh.valid_to > o.end_of_day
                                THEN o.end_of_day
                                ELSE sh.valid_to
                            END
                        )
                        ELSE 0
                    END
                ),
                0
            )
        ) AS active_age_minutes
    FROM ops.case_state_history sh
    WHERE sh.case_id = o.case_id
      AND sh.valid_from <= o.end_of_day
) active_time;
GO

CREATE INDEX IX_dw_fact_backlog_daily_team
    ON dw.fact_backlog_daily(snapshot_date_key, team_key)
    INCLUDE
    (
        priority_key,
        case_type_key,
        aging_bucket,
        overdue_flag,
        potential_credit_exposure_nzd
    );
GO

SELECT 'fact_case_lifecycle' AS table_name, COUNT_BIG(*) AS row_count
FROM dw.fact_case_lifecycle
UNION ALL
SELECT 'fact_interaction', COUNT_BIG(*) FROM dw.fact_interaction
UNION ALL
SELECT 'fact_backlog_daily', COUNT_BIG(*) FROM dw.fact_backlog_daily;
GO
