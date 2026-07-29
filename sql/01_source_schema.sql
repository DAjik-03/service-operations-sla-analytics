USE ServiceOperationsAnalytics;
GO

/*
The source layer represents a normalised operational case-management model.
The analytical star schema is built separately in the dw schema.
*/

DROP TABLE IF EXISTS ops.case_state_history;
DROP TABLE IF EXISTS ops.interactions;
DROP TABLE IF EXISTS ops.cases;
DROP TABLE IF EXISTS ops.sla_targets;
DROP TABLE IF EXISTS ops.customers;
DROP TABLE IF EXISTS ops.teams;
GO

CREATE TABLE ops.customers
(
    customer_id                   varchar(12)    NOT NULL,
    customer_segment              varchar(20)    NOT NULL,
    region                        varchar(30)    NOT NULL,
    monthly_contract_value_nzd    decimal(12, 2) NOT NULL,
    contract_start_date           date           NOT NULL,
    is_active                     bit            NOT NULL,
    CONSTRAINT PK_ops_customers PRIMARY KEY CLUSTERED (customer_id),
    CONSTRAINT CK_ops_customers_segment
        CHECK (customer_segment IN ('Standard', 'Growth', 'Enterprise')),
    CONSTRAINT CK_ops_customers_value
        CHECK (monthly_contract_value_nzd >= 0)
);

CREATE TABLE ops.teams
(
    team_id           tinyint      NOT NULL,
    team_code         varchar(10)  NOT NULL,
    team_name         varchar(50)  NOT NULL,
    service_scope     varchar(200) NOT NULL,
    reference_fte     smallint     NOT NULL,
    CONSTRAINT PK_ops_teams PRIMARY KEY CLUSTERED (team_id),
    CONSTRAINT UQ_ops_teams_code UNIQUE (team_code),
    CONSTRAINT UQ_ops_teams_name UNIQUE (team_name),
    CONSTRAINT CK_ops_teams_fte CHECK (reference_fte > 0)
);

CREATE TABLE ops.sla_targets
(
    sla_policy_id               smallint     NOT NULL,
    policy_version              varchar(20)  NOT NULL,
    customer_segment            varchar(20)  NOT NULL,
    priority                    char(2)      NOT NULL,
    response_target_minutes     int          NOT NULL,
    resolution_target_minutes   int          NOT NULL,
    service_credit_nzd          decimal(10,2) NOT NULL,
    effective_from              date         NOT NULL,
    effective_to                date         NOT NULL,
    CONSTRAINT PK_ops_sla_targets PRIMARY KEY CLUSTERED (sla_policy_id),
    CONSTRAINT UQ_ops_sla_targets_window
        UNIQUE (customer_segment, priority, effective_from),
    CONSTRAINT CK_ops_sla_targets_priority
        CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    CONSTRAINT CK_ops_sla_targets_dates
        CHECK (effective_to >= effective_from),
    CONSTRAINT CK_ops_sla_targets_minutes
        CHECK (response_target_minutes > 0 AND resolution_target_minutes > 0)
);

CREATE TABLE ops.cases
(
    case_id            varchar(20)  NOT NULL,
    customer_id        varchar(12)  NOT NULL,
    opened_at          datetime2(0) NOT NULL,
    channel            varchar(15)  NOT NULL,
    priority           char(2)      NOT NULL,
    case_type          varchar(40)  NOT NULL,
    initial_team_id    tinyint      NOT NULL,
    current_team_id    tinyint      NOT NULL,
    current_status     varchar(30)  NOT NULL,
    closed_at          datetime2(0) NULL,
    csat_score         tinyint      NULL,
    is_escalated       bit          NOT NULL,
    CONSTRAINT PK_ops_cases PRIMARY KEY CLUSTERED (case_id),
    CONSTRAINT FK_ops_cases_customer
        FOREIGN KEY (customer_id) REFERENCES ops.customers(customer_id),
    CONSTRAINT FK_ops_cases_initial_team
        FOREIGN KEY (initial_team_id) REFERENCES ops.teams(team_id),
    CONSTRAINT FK_ops_cases_current_team
        FOREIGN KEY (current_team_id) REFERENCES ops.teams(team_id),
    CONSTRAINT CK_ops_cases_priority
        CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    CONSTRAINT CK_ops_cases_channel
        CHECK (channel IN ('Email', 'Web', 'Phone', 'Chat')),
    CONSTRAINT CK_ops_cases_csat
        CHECK (csat_score IS NULL OR csat_score BETWEEN 1 AND 5),
    CONSTRAINT CK_ops_cases_closed
        CHECK (closed_at IS NULL OR closed_at >= opened_at)
);

CREATE INDEX IX_ops_cases_opened_at
    ON ops.cases(opened_at)
    INCLUDE (priority, case_type, current_team_id, closed_at);

CREATE INDEX IX_ops_cases_customer
    ON ops.cases(customer_id, opened_at);

CREATE TABLE ops.interactions
(
    interaction_id       bigint       NOT NULL,
    case_id              varchar(20)  NOT NULL,
    interaction_at       datetime2(0) NOT NULL,
    team_id              tinyint      NOT NULL,
    channel              varchar(15)  NOT NULL,
    interaction_type     varchar(40)  NOT NULL,
    handling_minutes     smallint     NOT NULL,
    CONSTRAINT PK_ops_interactions PRIMARY KEY CLUSTERED (interaction_id),
    CONSTRAINT FK_ops_interactions_case
        FOREIGN KEY (case_id) REFERENCES ops.cases(case_id),
    CONSTRAINT FK_ops_interactions_team
        FOREIGN KEY (team_id) REFERENCES ops.teams(team_id),
    CONSTRAINT CK_ops_interactions_handling
        CHECK (handling_minutes >= 0)
);

CREATE INDEX IX_ops_interactions_case_time
    ON ops.interactions(case_id, interaction_at)
    INCLUDE (team_id, interaction_type, handling_minutes);

CREATE TABLE ops.case_state_history
(
    state_history_id    bigint       NOT NULL,
    case_id             varchar(20)  NOT NULL,
    status              varchar(30)  NOT NULL,
    team_id             tinyint      NOT NULL,
    valid_from          datetime2(0) NOT NULL,
    valid_to            datetime2(0) NULL,
    CONSTRAINT PK_ops_case_state_history
        PRIMARY KEY CLUSTERED (state_history_id),
    CONSTRAINT FK_ops_case_state_history_case
        FOREIGN KEY (case_id) REFERENCES ops.cases(case_id),
    CONSTRAINT FK_ops_case_state_history_team
        FOREIGN KEY (team_id) REFERENCES ops.teams(team_id),
    CONSTRAINT CK_ops_case_state_history_dates
        CHECK (valid_to IS NULL OR valid_to >= valid_from)
);

CREATE INDEX IX_ops_case_state_history_case_time
    ON ops.case_state_history(case_id, valid_from, valid_to)
    INCLUDE (status, team_id);
GO
