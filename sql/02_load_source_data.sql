:setvar RawPath ".\data\raw"
:setvar ReferencePath ".\data\reference"

USE ServiceOperationsAnalytics;
GO

/*
CSV loading uses an all-text raw layer before typed operational tables.
Override RawPath and ReferencePath from sqlcmd for your environment.

Example:
sqlcmd -S .\SQLEXPRESS -E -i sql\02_load_source_data.sql ^
  -v RawPath="C:\project\data\raw" ReferencePath="C:\project\data\reference"
*/

DROP TABLE IF EXISTS raw.case_state_history;
DROP TABLE IF EXISTS raw.interactions;
DROP TABLE IF EXISTS raw.cases;
DROP TABLE IF EXISTS raw.sla_targets;
DROP TABLE IF EXISTS raw.customers;
DROP TABLE IF EXISTS raw.teams;
GO

CREATE TABLE raw.customers
(
    customer_id nvarchar(4000) NULL,
    customer_segment nvarchar(4000) NULL,
    region nvarchar(4000) NULL,
    monthly_contract_value_nzd nvarchar(4000) NULL,
    contract_start_date nvarchar(4000) NULL,
    is_active nvarchar(4000) NULL
);

CREATE TABLE raw.teams
(
    team_id nvarchar(4000) NULL,
    team_code nvarchar(4000) NULL,
    team_name nvarchar(4000) NULL,
    service_scope nvarchar(4000) NULL,
    reference_fte nvarchar(4000) NULL
);

CREATE TABLE raw.sla_targets
(
    sla_policy_id nvarchar(4000) NULL,
    policy_version nvarchar(4000) NULL,
    customer_segment nvarchar(4000) NULL,
    priority nvarchar(4000) NULL,
    response_target_minutes nvarchar(4000) NULL,
    resolution_target_minutes nvarchar(4000) NULL,
    service_credit_nzd nvarchar(4000) NULL,
    effective_from nvarchar(4000) NULL,
    effective_to nvarchar(4000) NULL
);

CREATE TABLE raw.cases
(
    case_id nvarchar(4000) NULL,
    customer_id nvarchar(4000) NULL,
    opened_at nvarchar(4000) NULL,
    channel nvarchar(4000) NULL,
    priority nvarchar(4000) NULL,
    case_type nvarchar(4000) NULL,
    initial_team_id nvarchar(4000) NULL,
    current_team_id nvarchar(4000) NULL,
    current_status nvarchar(4000) NULL,
    closed_at nvarchar(4000) NULL,
    csat_score nvarchar(4000) NULL,
    is_escalated nvarchar(4000) NULL
);

CREATE TABLE raw.interactions
(
    interaction_id nvarchar(4000) NULL,
    case_id nvarchar(4000) NULL,
    interaction_at nvarchar(4000) NULL,
    team_id nvarchar(4000) NULL,
    channel nvarchar(4000) NULL,
    interaction_type nvarchar(4000) NULL,
    handling_minutes nvarchar(4000) NULL
);

CREATE TABLE raw.case_state_history
(
    state_history_id nvarchar(4000) NULL,
    case_id nvarchar(4000) NULL,
    status nvarchar(4000) NULL,
    team_id nvarchar(4000) NULL,
    valid_from nvarchar(4000) NULL,
    valid_to nvarchar(4000) NULL
);
GO

BULK INSERT raw.customers
FROM '$(RawPath)/customers.csv'
WITH
(
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDQUOTE = '"',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);

BULK INSERT raw.teams
FROM '$(ReferencePath)/teams.csv'
WITH
(
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDQUOTE = '"',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);

BULK INSERT raw.sla_targets
FROM '$(ReferencePath)/sla_targets.csv'
WITH
(
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDQUOTE = '"',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);

BULK INSERT raw.cases
FROM '$(RawPath)/cases.csv'
WITH
(
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDQUOTE = '"',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);

BULK INSERT raw.interactions
FROM '$(RawPath)/interactions.csv'
WITH
(
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDQUOTE = '"',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);

BULK INSERT raw.case_state_history
FROM '$(RawPath)/case_state_history.csv'
WITH
(
    FORMAT = 'CSV',
    FIRSTROW = 2,
    FIELDQUOTE = '"',
    ROWTERMINATOR = '0x0a',
    TABLOCK
);
GO

DELETE FROM ops.case_state_history;
DELETE FROM ops.interactions;
DELETE FROM ops.cases;
DELETE FROM ops.sla_targets;
DELETE FROM ops.customers;
DELETE FROM ops.teams;
GO

INSERT ops.teams
(
    team_id,
    team_code,
    team_name,
    service_scope,
    reference_fte
)
SELECT
    TRY_CONVERT(tinyint, TRIM(team_id)),
    TRIM(team_code),
    TRIM(team_name),
    TRIM(service_scope),
    TRY_CONVERT(smallint, TRIM(REPLACE(reference_fte, CHAR(13), '')))
FROM raw.teams;

INSERT ops.customers
(
    customer_id,
    customer_segment,
    region,
    monthly_contract_value_nzd,
    contract_start_date,
    is_active
)
SELECT
    TRIM(customer_id),
    TRIM(customer_segment),
    TRIM(region),
    TRY_CONVERT(decimal(12,2), TRIM(monthly_contract_value_nzd)),
    TRY_CONVERT(date, TRIM(contract_start_date)),
    TRY_CONVERT(bit, TRIM(REPLACE(is_active, CHAR(13), '')))
FROM raw.customers;

INSERT ops.sla_targets
(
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
    TRY_CONVERT(smallint, TRIM(sla_policy_id)),
    TRIM(policy_version),
    TRIM(customer_segment),
    TRIM(priority),
    TRY_CONVERT(int, TRIM(response_target_minutes)),
    TRY_CONVERT(int, TRIM(resolution_target_minutes)),
    TRY_CONVERT(decimal(10,2), TRIM(service_credit_nzd)),
    TRY_CONVERT(date, TRIM(effective_from)),
    TRY_CONVERT(date, TRIM(REPLACE(effective_to, CHAR(13), '')))
FROM raw.sla_targets;

INSERT ops.cases
(
    case_id,
    customer_id,
    opened_at,
    channel,
    priority,
    case_type,
    initial_team_id,
    current_team_id,
    current_status,
    closed_at,
    csat_score,
    is_escalated
)
SELECT
    TRIM(case_id),
    TRIM(customer_id),
    TRY_CONVERT(datetime2(0), TRIM(opened_at)),
    TRIM(channel),
    TRIM(priority),
    TRIM(case_type),
    TRY_CONVERT(tinyint, TRIM(initial_team_id)),
    TRY_CONVERT(tinyint, TRIM(current_team_id)),
    TRIM(current_status),
    TRY_CONVERT(datetime2(0), NULLIF(TRIM(closed_at), '')),
    TRY_CONVERT(tinyint, TRY_CONVERT(decimal(3,1), NULLIF(TRIM(csat_score), ''))),
    TRY_CONVERT(bit, TRIM(REPLACE(is_escalated, CHAR(13), '')))
FROM raw.cases;

INSERT ops.interactions
(
    interaction_id,
    case_id,
    interaction_at,
    team_id,
    channel,
    interaction_type,
    handling_minutes
)
SELECT
    TRY_CONVERT(bigint, TRIM(interaction_id)),
    TRIM(case_id),
    TRY_CONVERT(datetime2(0), TRIM(interaction_at)),
    TRY_CONVERT(tinyint, TRIM(team_id)),
    TRIM(channel),
    TRIM(interaction_type),
    TRY_CONVERT(smallint, TRIM(REPLACE(handling_minutes, CHAR(13), '')))
FROM raw.interactions;

INSERT ops.case_state_history
(
    state_history_id,
    case_id,
    status,
    team_id,
    valid_from,
    valid_to
)
SELECT
    TRY_CONVERT(bigint, TRIM(state_history_id)),
    TRIM(case_id),
    TRIM(status),
    TRY_CONVERT(tinyint, TRIM(team_id)),
    TRY_CONVERT(datetime2(0), TRIM(valid_from)),
    TRY_CONVERT(datetime2(0), NULLIF(TRIM(REPLACE(valid_to, CHAR(13), '')), ''))
FROM raw.case_state_history;
GO

IF NOT EXISTS (SELECT 1 FROM ops.cases)
    THROW 51001, 'No cases were loaded. Check RawPath and CSV generation.', 1;

IF EXISTS
(
    SELECT 1
    FROM raw.cases r
    WHERE TRY_CONVERT(datetime2(0), TRIM(r.opened_at)) IS NULL
       OR TRY_CONVERT(tinyint, TRIM(r.initial_team_id)) IS NULL
)
    THROW 51002, 'One or more source case rows failed typed conversion.', 1;
GO

SELECT
    'customers' AS table_name,
    COUNT_BIG(*) AS row_count
FROM ops.customers
UNION ALL
SELECT 'teams', COUNT_BIG(*) FROM ops.teams
UNION ALL
SELECT 'sla_targets', COUNT_BIG(*) FROM ops.sla_targets
UNION ALL
SELECT 'cases', COUNT_BIG(*) FROM ops.cases
UNION ALL
SELECT 'interactions', COUNT_BIG(*) FROM ops.interactions
UNION ALL
SELECT 'case_state_history', COUNT_BIG(*) FROM ops.case_state_history;
GO
