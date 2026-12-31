# DataTrust Sentinel — Database

PostgreSQL 17 database schema for the DataTrust Sentinel data quality and observability platform.

## Quick Start

```bash
# Build and run with Docker
docker build -t datatrust-db ./database
docker run -d --name datatrust-db -p 5432:5432 datatrust-db

# Connect
psql postgresql://datatrust:datatrust@localhost:5432/datatrust
```

## Alembic Migrations

```bash
cd database
pip install alembic psycopg2-binary

# Run migrations
export DATABASE_URL=postgresql://datatrust:datatrust@localhost:5432/datatrust
alembic upgrade head

# Rollback
alembic downgrade -1
```

## Directory Structure

```
database/
├── schema/
│   ├── 001_tables.sql      # 25 tables + enums + updated_at triggers
│   ├── 002_indexes.sql      # Composite, GIN, partial, unique indexes
│   ├── 003_views.sql        # 7 materialized views
│   └── 004_functions.sql    # 4 functions + audit triggers
├── seed/
│   ├── seed_users.sql            # 5 users (admin/engineer/steward/analyst/viewer)
│   ├── seed_data_sources.sql     # 3 sources (PostgreSQL/CSV/S3)
│   ├── seed_datasets.sql         # 10 datasets across 4 domains
│   ├── seed_quality_rules.sql    # 20 rules (not_null/unique/range/regex/custom/referential/freshness)
│   ├── seed_slo_definitions.sql  # 5 SLO definitions
│   ├── seed_alert_rules.sql      # 8 alert rules
│   └── seed_scheduled_jobs.sql   # 3 scheduled jobs
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 001_initial_schema.py
│       └── 002_seed_data.py
├── init/                    # Docker entrypoint scripts
│   ├── 01_schema.sql
│   └── 02_seed.sql
├── alembic.ini
├── Dockerfile               # PostgreSQL 17 Alpine
├── README.md
└── SCHEMA.md                # Detailed table documentation
```

## Entity Relationship Diagram

```mermaid
erDiagram
    users ||--o{ data_sources : creates
    users ||--o{ datasets : owns
    users ||--o{ profiling_runs : triggers
    users ||--o{ quality_rules : creates
    users ||--o{ incidents : assigned_to
    users ||--o{ anomalies : resolves
    users ||--o{ scheduled_jobs : creates
    users ||--o{ reports : generates
    users ||--o{ alert_rules : creates
    users ||--o{ alerts : acknowledges
    users ||--o{ audit_log : performs

    data_sources ||--o{ datasets : contains

    datasets ||--o{ dataset_columns : has
    datasets ||--o{ profiling_runs : profiled_in
    datasets ||--o{ quality_rules : validated_by
    datasets ||--o{ anomalies : detected_in
    datasets ||--o{ trust_scores : scored_in
    datasets ||--o{ incidents : related_to
    datasets ||--o{ classification_scans : scanned_in
    datasets ||--o{ lineage_nodes : mapped_in
    datasets ||--o{ alerts : monitored_by
    datasets ||--o{ alert_rules : watched_by
    datasets ||--o{ slo_definitions : tracked_by

    profiling_runs ||--o{ profiling_results : produces
    profiling_runs ||--o{ schema_snapshots : captures
    profiling_runs ||--o{ rule_results : validates
    profiling_runs ||--o{ anomalies : detects
    profiling_runs ||--o{ trust_scores : computes

    quality_rules ||--o{ rule_results : evaluated_in

    anomalies ||--o| incidents : escalated_to

    incidents ||--o{ incident_events : tracked_by

    scheduled_jobs ||--o{ job_runs : executed_as

    reports ||--o{ report_schedules : scheduled_by

    alert_rules ||--o{ alerts : fires

    lineage_nodes ||--o{ lineage_edges : source_of
    lineage_nodes ||--o{ lineage_edges : target_of

    classification_scans ||--o{ classification_results : produces

    users {
        bigint id PK
        varchar email UK
        varchar name
        user_role role
        varchar password_hash
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    data_sources {
        bigint id PK
        varchar name
        source_type type
        jsonb connection_config
        source_status status
        bigint created_by FK
        timestamptz last_tested_at
    }

    datasets {
        bigint id PK
        bigint source_id FK
        varchar name
        varchar table_name
        domain_type domain
        sensitivity_level sensitivity_level
        bigint owner_id FK
    }

    dataset_columns {
        bigint id PK
        bigint dataset_id FK
        varchar name
        varchar data_type
        int ordinal_position
        boolean is_pii
    }

    profiling_runs {
        bigint id PK
        bigint dataset_id FK
        run_status status
        bigint row_count
        int column_count
        jsonb run_metadata
    }

    profiling_results {
        bigint id PK
        bigint run_id FK
        varchar column_name
        profiling_metric metric_name
        numeric metric_value
    }

    quality_rules {
        bigint id PK
        bigint dataset_id FK
        varchar name
        rule_type rule_type
        jsonb expression
        severity_level severity
        boolean is_active
    }

    rule_results {
        bigint id PK
        bigint rule_id FK
        bigint run_id FK
        boolean passed
        int failed_count
        jsonb failed_sample
    }

    anomalies {
        bigint id PK
        bigint dataset_id FK
        bigint run_id FK
        anomaly_type anomaly_type
        severity_level severity
        numeric score
        anomaly_status status
    }

    trust_scores {
        bigint id PK
        bigint dataset_id FK
        bigint run_id FK
        numeric overall_score
        numeric completeness
        numeric validity
        numeric uniqueness
        numeric timeliness
        numeric consistency
        numeric accuracy
        jsonb weights
    }

    trust_score_history {
        bigint id PK
        bigint dataset_id
        numeric overall_score
        timestamptz computed_at
    }

    domain_trust_scores {
        bigint id PK
        varchar domain
        numeric overall_score
        int dataset_count
    }

    incidents {
        bigint id PK
        varchar title
        severity_level severity
        incident_status status
        bigint source_anomaly_id FK
        bigint dataset_id FK
        bigint assigned_to FK
        text llm_explanation
        timestamptz sla_deadline_at
    }

    incident_events {
        bigint id PK
        bigint incident_id FK
        incident_event_type event_type
        bigint actor_id FK
        jsonb details
    }

    slo_definitions {
        bigint id PK
        varchar name
        slo_metric metric
        numeric target_value
        numeric warning_threshold
        slo_period period
    }

    scheduled_jobs {
        bigint id PK
        varchar name
        job_type job_type
        varchar schedule_cron
        boolean is_active
        jsonb config
    }

    job_runs {
        bigint id PK
        bigint job_id FK
        run_status status
        jsonb result
    }

    reports {
        bigint id PK
        varchar name
        report_type report_type
        report_format format
        varchar content_path
    }

    report_schedules {
        bigint id PK
        bigint report_id FK
        varchar schedule_cron
        jsonb recipients
    }

    alert_rules {
        bigint id PK
        varchar name
        alert_metric metric
        alert_operator operator
        numeric threshold
        severity_level severity
        jsonb notification_channels
    }

    alerts {
        bigint id PK
        bigint rule_id FK
        bigint dataset_id FK
        numeric metric_value
        numeric threshold_value
        alert_status status
    }

    lineage_nodes {
        bigint id PK
        bigint dataset_id FK
        lineage_node_type node_type
        varchar name
        jsonb metadata
    }

    lineage_edges {
        bigint id PK
        bigint source_node_id FK
        bigint target_node_id FK
        varchar relationship_type
    }

    audit_log {
        bigint id PK
        bigint user_id FK
        audit_action action
        varchar resource_type
        bigint resource_id
        jsonb old_values
        jsonb new_values
        inet ip_address
    }

    classification_scans {
        bigint id PK
        bigint dataset_id FK
        scan_status status
    }

    classification_results {
        bigint id PK
        bigint scan_id FK
        varchar column_name
        pii_type detected_type
        numeric confidence
        boolean is_confirmed
    }

    schema_snapshots {
        bigint id PK
        bigint dataset_id FK
        bigint run_id FK
        jsonb snapshot
        jsonb diff_from_previous
    }
```

## Key Design Decisions

| Decision | Rationale |
|----------|-----------|
| TIMESTAMPTZ everywhere | Correct cross-timezone behavior |
| JSONB for configs | Flexible connector configs without schema changes |
| Partitioned trust_score_history | Efficient time-series queries and partition pruning |
| GIN indexes on JSONB | Fast containment queries on config/metadata |
| Partial indexes on status | Optimized for common "active/open" queries |
| Audit trigger on key tables | Automatic mutation logging with old/new values |
| 6 DAMA-DMBOK dimensions | Industry-standard trust score breakdown |
| Enum types | Type safety + efficient storage vs VARCHAR |

## Seed Data Summary

| Entity | Count | Notes |
|--------|-------|-------|
| Users | 5 | One per role (admin, engineer, steward, analyst, viewer) |
| Data Sources | 3 | PostgreSQL, CSV, S3 |
| Datasets | 10 | Across finance, sales, HR, ops domains |
| Quality Rules | 20 | All 7 rule types represented |
| SLO Definitions | 5 | Trust score, anomaly rate, freshness |
| Alert Rules | 8 | Various metrics and thresholds |
| Scheduled Jobs | 3 | Daily profiling, weekly report, hourly alerts |

## Contributors

- Kushal Krishna Chunduru
- Vedant Chaudhari
- Aricia Dubey
- Dhanshri Deshpande
