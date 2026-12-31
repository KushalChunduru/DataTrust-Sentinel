-- DataTrust Sentinel — Core Schema
-- PostgreSQL 17+
-- All timestamps use TIMESTAMPTZ

-- =============================================================================
-- ENUMS
-- =============================================================================

CREATE TYPE user_role AS ENUM ('admin', 'engineer', 'steward', 'analyst', 'viewer');

CREATE TYPE source_type AS ENUM (
    'postgresql', 'mysql', 'snowflake', 'bigquery',
    'mongodb', 's3', 'csv', 'kafka', 'mssql', 'sqlite'
);
CREATE TYPE source_status AS ENUM ('active', 'inactive', 'error');

CREATE TYPE domain_type AS ENUM ('finance', 'sales', 'hr', 'ops', 'marketing');
CREATE TYPE sensitivity_level AS ENUM ('public', 'internal', 'confidential', 'restricted');

CREATE TYPE run_status AS ENUM ('pending', 'running', 'completed', 'failed');

CREATE TYPE rule_type AS ENUM (
    'not_null', 'unique', 'range', 'regex',
    'custom_sql', 'referential', 'freshness'
);
CREATE TYPE severity_level AS ENUM ('critical', 'high', 'medium', 'low');

CREATE TYPE anomaly_type AS ENUM (
    'null_spike', 'volume_drop', 'distribution_drift', 'schema_change',
    'freshness_breach', 'duplicate_burst', 'category_shift'
);
CREATE TYPE anomaly_status AS ENUM ('open', 'acknowledged', 'resolved', 'false_positive');

CREATE TYPE incident_status AS ENUM (
    'open', 'investigating', 'mitigating', 'resolved', 'closed'
);
CREATE TYPE incident_event_type AS ENUM (
    'created', 'assigned', 'commented', 'status_changed', 'resolved'
);

CREATE TYPE slo_metric AS ENUM (
    'freshness_lag', 'trust_score', 'anomaly_rate', 'rule_pass_rate'
);
CREATE TYPE slo_period AS ENUM ('daily', 'weekly', 'monthly');

CREATE TYPE job_type AS ENUM ('profiling', 'validation', 'report', 'alert_check');

CREATE TYPE report_type AS ENUM (
    'trust_score', 'anomaly_summary', 'profiling_detail', 'compliance', 'custom'
);
CREATE TYPE report_format AS ENUM ('pdf', 'html', 'json');

CREATE TYPE alert_operator AS ENUM ('lt', 'gt', 'eq', 'change_pct');
CREATE TYPE alert_metric AS ENUM (
    'trust_score', 'null_pct', 'row_count', 'freshness_lag', 'anomaly_count'
);
CREATE TYPE alert_status AS ENUM ('fired', 'acknowledged', 'resolved');

CREATE TYPE lineage_node_type AS ENUM ('source', 'transform', 'destination');

CREATE TYPE audit_action AS ENUM (
    'create', 'update', 'delete', 'login', 'export', 'query'
);

CREATE TYPE profiling_metric AS ENUM (
    'null_count', 'null_pct', 'unique_count', 'unique_pct',
    'min', 'max', 'mean', 'median', 'stddev',
    'row_count', 'distinct_ratio', 'pattern_count'
);

CREATE TYPE pii_type AS ENUM (
    'email', 'phone', 'aadhaar', 'pan', 'ssn',
    'credit_card', 'name', 'address', 'dob', 'ip', 'custom'
);

CREATE TYPE scan_status AS ENUM ('pending', 'running', 'completed', 'failed');

-- =============================================================================
-- TABLES
-- =============================================================================

-- Users
CREATE TABLE users (
    id              BIGSERIAL PRIMARY KEY,
    email           VARCHAR(255) NOT NULL UNIQUE,
    name            VARCHAR(255) NOT NULL,
    role            user_role NOT NULL DEFAULT 'viewer',
    password_hash   VARCHAR(255) NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Data Sources
CREATE TABLE data_sources (
    id                BIGSERIAL PRIMARY KEY,
    name              VARCHAR(255) NOT NULL,
    type              source_type NOT NULL,
    connection_config JSONB NOT NULL DEFAULT '{}',
    status            source_status NOT NULL DEFAULT 'active',
    created_by        BIGINT NOT NULL REFERENCES users(id),
    last_tested_at    TIMESTAMPTZ,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Datasets
CREATE TABLE datasets (
    id                BIGSERIAL PRIMARY KEY,
    source_id         BIGINT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    name              VARCHAR(255) NOT NULL,
    table_name        VARCHAR(255),
    schema_name       VARCHAR(255) DEFAULT 'public',
    description       TEXT,
    domain            domain_type,
    sensitivity_level sensitivity_level NOT NULL DEFAULT 'internal',
    owner_id          BIGINT REFERENCES users(id),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Dataset Columns
CREATE TABLE dataset_columns (
    id                BIGSERIAL PRIMARY KEY,
    dataset_id        BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name              VARCHAR(255) NOT NULL,
    data_type         VARCHAR(100) NOT NULL,
    ordinal_position  INT NOT NULL,
    is_nullable       BOOLEAN NOT NULL DEFAULT TRUE,
    is_pii            BOOLEAN NOT NULL DEFAULT FALSE,
    sensitivity_label VARCHAR(50),
    description       TEXT
);

-- Profiling Runs
CREATE TABLE profiling_runs (
    id              BIGSERIAL PRIMARY KEY,
    dataset_id      BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    triggered_by    BIGINT REFERENCES users(id),
    status          run_status NOT NULL DEFAULT 'pending',
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    row_count       BIGINT,
    column_count    INT,
    error_message   TEXT,
    run_metadata    JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Profiling Results
CREATE TABLE profiling_results (
    id              BIGSERIAL PRIMARY KEY,
    run_id          BIGINT NOT NULL REFERENCES profiling_runs(id) ON DELETE CASCADE,
    column_name     VARCHAR(255) NOT NULL,
    metric_name     profiling_metric NOT NULL,
    metric_value    NUMERIC,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Schema Snapshots
CREATE TABLE schema_snapshots (
    id                  BIGSERIAL PRIMARY KEY,
    dataset_id          BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    run_id              BIGINT REFERENCES profiling_runs(id),
    snapshot            JSONB NOT NULL,
    diff_from_previous  JSONB,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Quality Rules
CREATE TABLE quality_rules (
    id              BIGSERIAL PRIMARY KEY,
    dataset_id      BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    name            VARCHAR(255) NOT NULL,
    description     TEXT,
    rule_type       rule_type NOT NULL,
    column_name     VARCHAR(255),
    expression      JSONB NOT NULL DEFAULT '{}',
    severity        severity_level NOT NULL DEFAULT 'medium',
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      BIGINT REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Rule Results
CREATE TABLE rule_results (
    id                BIGSERIAL PRIMARY KEY,
    rule_id           BIGINT NOT NULL REFERENCES quality_rules(id) ON DELETE CASCADE,
    run_id            BIGINT NOT NULL REFERENCES profiling_runs(id) ON DELETE CASCADE,
    passed            BOOLEAN NOT NULL,
    failed_count      INT NOT NULL DEFAULT 0,
    failed_sample     JSONB,
    execution_time_ms INT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Anomalies
CREATE TABLE anomalies (
    id                  BIGSERIAL PRIMARY KEY,
    dataset_id          BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    run_id              BIGINT REFERENCES profiling_runs(id),
    column_name         VARCHAR(255),
    anomaly_type        anomaly_type NOT NULL,
    severity            severity_level NOT NULL DEFAULT 'medium',
    score               NUMERIC,
    expected_value      VARCHAR(255),
    actual_value        VARCHAR(255),
    model_used          VARCHAR(100),
    model_justification TEXT,
    description         TEXT,
    status              anomaly_status NOT NULL DEFAULT 'open',
    detected_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at         TIMESTAMPTZ,
    resolved_by         BIGINT REFERENCES users(id)
);

-- Trust Scores
CREATE TABLE trust_scores (
    id              BIGSERIAL PRIMARY KEY,
    dataset_id      BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    run_id          BIGINT REFERENCES profiling_runs(id),
    overall_score   NUMERIC(5,2) NOT NULL,
    completeness    NUMERIC(5,2),
    validity        NUMERIC(5,2),
    uniqueness      NUMERIC(5,2),
    timeliness      NUMERIC(5,2),
    consistency     NUMERIC(5,2),
    accuracy        NUMERIC(5,2),
    weights         JSONB DEFAULT '{"completeness":0.2,"validity":0.2,"uniqueness":0.15,"timeliness":0.15,"consistency":0.15,"accuracy":0.15}',
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Trust Score History (partitioned by month)
CREATE TABLE trust_score_history (
    id              BIGSERIAL,
    dataset_id      BIGINT NOT NULL,
    run_id          BIGINT,
    overall_score   NUMERIC(5,2) NOT NULL,
    completeness    NUMERIC(5,2),
    validity        NUMERIC(5,2),
    uniqueness      NUMERIC(5,2),
    timeliness      NUMERIC(5,2),
    consistency     NUMERIC(5,2),
    accuracy        NUMERIC(5,2),
    weights         JSONB,
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (id, computed_at)
) PARTITION BY RANGE (computed_at);

-- Create partitions for 2025-2027
CREATE TABLE trust_score_history_2025_01 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-01-01') TO ('2025-02-01');
CREATE TABLE trust_score_history_2025_02 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-02-01') TO ('2025-03-01');
CREATE TABLE trust_score_history_2025_03 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-03-01') TO ('2025-04-01');
CREATE TABLE trust_score_history_2025_04 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-04-01') TO ('2025-05-01');
CREATE TABLE trust_score_history_2025_05 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-05-01') TO ('2025-06-01');
CREATE TABLE trust_score_history_2025_06 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-06-01') TO ('2025-07-01');
CREATE TABLE trust_score_history_2025_07 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-07-01') TO ('2025-08-01');
CREATE TABLE trust_score_history_2025_08 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-08-01') TO ('2025-09-01');
CREATE TABLE trust_score_history_2025_09 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-09-01') TO ('2025-10-01');
CREATE TABLE trust_score_history_2025_10 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-10-01') TO ('2025-11-01');
CREATE TABLE trust_score_history_2025_11 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-11-01') TO ('2025-12-01');
CREATE TABLE trust_score_history_2025_12 PARTITION OF trust_score_history
    FOR VALUES FROM ('2025-12-01') TO ('2026-01-01');
CREATE TABLE trust_score_history_2026_01 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');
CREATE TABLE trust_score_history_2026_02 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-02-01') TO ('2026-03-01');
CREATE TABLE trust_score_history_2026_03 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-03-01') TO ('2026-04-01');
CREATE TABLE trust_score_history_2026_04 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-04-01') TO ('2026-05-01');
CREATE TABLE trust_score_history_2026_05 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-05-01') TO ('2026-06-01');
CREATE TABLE trust_score_history_2026_06 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-06-01') TO ('2026-07-01');
CREATE TABLE trust_score_history_2026_07 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');
CREATE TABLE trust_score_history_2026_08 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-08-01') TO ('2026-09-01');
CREATE TABLE trust_score_history_2026_09 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-09-01') TO ('2026-10-01');
CREATE TABLE trust_score_history_2026_10 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-10-01') TO ('2026-11-01');
CREATE TABLE trust_score_history_2026_11 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
CREATE TABLE trust_score_history_2026_12 PARTITION OF trust_score_history
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');

-- Domain Trust Scores
CREATE TABLE domain_trust_scores (
    id              BIGSERIAL PRIMARY KEY,
    domain          VARCHAR(50) NOT NULL,
    overall_score   NUMERIC(5,2) NOT NULL,
    completeness    NUMERIC(5,2),
    validity        NUMERIC(5,2),
    uniqueness      NUMERIC(5,2),
    timeliness      NUMERIC(5,2),
    consistency     NUMERIC(5,2),
    accuracy        NUMERIC(5,2),
    dataset_count   INT NOT NULL DEFAULT 0,
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Incidents
CREATE TABLE incidents (
    id                BIGSERIAL PRIMARY KEY,
    title             VARCHAR(500) NOT NULL,
    description       TEXT,
    severity          severity_level NOT NULL DEFAULT 'medium',
    status            incident_status NOT NULL DEFAULT 'open',
    source_anomaly_id BIGINT REFERENCES anomalies(id),
    dataset_id        BIGINT REFERENCES datasets(id),
    assigned_to       BIGINT REFERENCES users(id),
    root_cause        TEXT,
    llm_explanation   TEXT,
    resolution        TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at       TIMESTAMPTZ,
    sla_deadline_at   TIMESTAMPTZ
);

-- Incident Events
CREATE TABLE incident_events (
    id              BIGSERIAL PRIMARY KEY,
    incident_id     BIGINT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    event_type      incident_event_type NOT NULL,
    actor_id        BIGINT REFERENCES users(id),
    details         JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- SLO Definitions
CREATE TABLE slo_definitions (
    id                BIGSERIAL PRIMARY KEY,
    name              VARCHAR(255) NOT NULL,
    metric            slo_metric NOT NULL,
    target_value      NUMERIC NOT NULL,
    warning_threshold NUMERIC NOT NULL,
    dataset_id        BIGINT REFERENCES datasets(id),
    period            slo_period NOT NULL DEFAULT 'daily',
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Scheduled Jobs
CREATE TABLE scheduled_jobs (
    id                BIGSERIAL PRIMARY KEY,
    name              VARCHAR(255) NOT NULL,
    job_type          job_type NOT NULL,
    dataset_id        BIGINT REFERENCES datasets(id),
    schedule_cron     VARCHAR(100),
    schedule_interval VARCHAR(50),
    is_active         BOOLEAN NOT NULL DEFAULT TRUE,
    last_run_at       TIMESTAMPTZ,
    next_run_at       TIMESTAMPTZ,
    config            JSONB DEFAULT '{}',
    created_by        BIGINT REFERENCES users(id),
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Job Runs
CREATE TABLE job_runs (
    id              BIGSERIAL PRIMARY KEY,
    job_id          BIGINT NOT NULL REFERENCES scheduled_jobs(id) ON DELETE CASCADE,
    status          run_status NOT NULL DEFAULT 'pending',
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ,
    result          JSONB,
    error_message   TEXT
);

-- Reports
CREATE TABLE reports (
    id              BIGSERIAL PRIMARY KEY,
    name            VARCHAR(255) NOT NULL,
    report_type     report_type NOT NULL,
    dataset_id      BIGINT REFERENCES datasets(id),
    domain          VARCHAR(50),
    format          report_format NOT NULL DEFAULT 'html',
    content_path    VARCHAR(500),
    generated_by    BIGINT REFERENCES users(id),
    parameters      JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Report Schedules
CREATE TABLE report_schedules (
    id              BIGSERIAL PRIMARY KEY,
    report_id       BIGINT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    schedule_cron   VARCHAR(100) NOT NULL,
    recipients      JSONB NOT NULL DEFAULT '[]',
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    last_sent_at    TIMESTAMPTZ
);

-- Alert Rules
CREATE TABLE alert_rules (
    id                     BIGSERIAL PRIMARY KEY,
    name                   VARCHAR(255) NOT NULL,
    dataset_id             BIGINT REFERENCES datasets(id),
    metric                 alert_metric NOT NULL,
    operator               alert_operator NOT NULL,
    threshold              NUMERIC NOT NULL,
    severity               severity_level NOT NULL DEFAULT 'medium',
    notification_channels  JSONB NOT NULL DEFAULT '["email"]',
    is_active              BOOLEAN NOT NULL DEFAULT TRUE,
    created_by             BIGINT REFERENCES users(id),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Alerts
CREATE TABLE alerts (
    id                BIGSERIAL PRIMARY KEY,
    rule_id           BIGINT NOT NULL REFERENCES alert_rules(id) ON DELETE CASCADE,
    dataset_id        BIGINT REFERENCES datasets(id),
    run_id            BIGINT REFERENCES profiling_runs(id),
    metric_value      NUMERIC NOT NULL,
    threshold_value   NUMERIC NOT NULL,
    message           TEXT,
    status            alert_status NOT NULL DEFAULT 'fired',
    fired_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at   TIMESTAMPTZ,
    acknowledged_by   BIGINT REFERENCES users(id)
);

-- Lineage Nodes
CREATE TABLE lineage_nodes (
    id              BIGSERIAL PRIMARY KEY,
    dataset_id      BIGINT REFERENCES datasets(id),
    node_type       lineage_node_type NOT NULL,
    name            VARCHAR(255) NOT NULL,
    metadata        JSONB DEFAULT '{}'
);

-- Lineage Edges
CREATE TABLE lineage_edges (
    id                  BIGSERIAL PRIMARY KEY,
    source_node_id      BIGINT NOT NULL REFERENCES lineage_nodes(id) ON DELETE CASCADE,
    target_node_id      BIGINT NOT NULL REFERENCES lineage_nodes(id) ON DELETE CASCADE,
    relationship_type   VARCHAR(100),
    metadata            JSONB DEFAULT '{}'
);

-- Audit Log
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT REFERENCES users(id),
    action          audit_action NOT NULL,
    resource_type   VARCHAR(100) NOT NULL,
    resource_id     BIGINT,
    old_values      JSONB,
    new_values      JSONB,
    ip_address      INET,
    user_agent      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Classification Scans
CREATE TABLE classification_scans (
    id              BIGSERIAL PRIMARY KEY,
    dataset_id      BIGINT NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    run_id          BIGINT REFERENCES profiling_runs(id),
    status          scan_status NOT NULL DEFAULT 'pending',
    started_at      TIMESTAMPTZ,
    completed_at    TIMESTAMPTZ
);

-- Classification Results
CREATE TABLE classification_results (
    id              BIGSERIAL PRIMARY KEY,
    scan_id         BIGINT NOT NULL REFERENCES classification_scans(id) ON DELETE CASCADE,
    column_name     VARCHAR(255) NOT NULL,
    detected_type   pii_type NOT NULL,
    confidence      NUMERIC NOT NULL,
    sample_masked   VARCHAR(500),
    is_confirmed    BOOLEAN NOT NULL DEFAULT FALSE
);

-- =============================================================================
-- updated_at triggers
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();

CREATE TRIGGER trg_data_sources_updated_at
    BEFORE UPDATE ON data_sources
    FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();

CREATE TRIGGER trg_datasets_updated_at
    BEFORE UPDATE ON datasets
    FOR EACH ROW EXECUTE FUNCTION fn_set_updated_at();
