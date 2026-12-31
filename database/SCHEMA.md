# DataTrust Sentinel — Schema Documentation

Detailed column-level documentation for all 25 tables.

---

## users

User accounts for the platform.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | Auto-increment user ID |
| email | VARCHAR(255) | NOT NULL, UNIQUE | Login email address |
| name | VARCHAR(255) | NOT NULL | Display name |
| role | user_role | NOT NULL, DEFAULT 'viewer' | One of: admin, engineer, steward, analyst, viewer |
| password_hash | VARCHAR(255) | NOT NULL | Bcrypt-hashed password |
| is_active | BOOLEAN | NOT NULL, DEFAULT TRUE | Soft-delete flag |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | Account creation time |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | Last modification (auto-updated via trigger) |

---

## data_sources

External data source connections.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | Auto-increment source ID |
| name | VARCHAR(255) | NOT NULL | Human-readable source name |
| type | source_type | NOT NULL | postgresql/mysql/snowflake/bigquery/mongodb/s3/csv/kafka/mssql/sqlite |
| connection_config | JSONB | NOT NULL, DEFAULT '{}' | Encrypted connection parameters (host, port, credentials, etc.) |
| status | source_status | NOT NULL, DEFAULT 'active' | active/inactive/error |
| created_by | BIGINT | FK → users(id) | User who registered this source |
| last_tested_at | TIMESTAMPTZ | | Last successful connection test |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | Auto-updated via trigger |

---

## datasets

Logical datasets discovered or registered from data sources.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| source_id | BIGINT | FK → data_sources(id), ON DELETE CASCADE | Parent data source |
| name | VARCHAR(255) | NOT NULL | Display name |
| table_name | VARCHAR(255) | | Physical table/file name |
| schema_name | VARCHAR(255) | DEFAULT 'public' | Database schema (PostgreSQL) |
| description | TEXT | | Free-text description |
| domain | domain_type | | finance/sales/hr/ops/marketing |
| sensitivity_level | sensitivity_level | NOT NULL, DEFAULT 'internal' | public/internal/confidential/restricted |
| owner_id | BIGINT | FK → users(id) | Data owner/steward |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |
| updated_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | Auto-updated via trigger |

---

## dataset_columns

Column metadata for each dataset.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | Parent dataset |
| name | VARCHAR(255) | NOT NULL | Column name |
| data_type | VARCHAR(100) | NOT NULL | SQL data type |
| ordinal_position | INT | NOT NULL | Column order (1-based) |
| is_nullable | BOOLEAN | DEFAULT TRUE | Whether NULLs are allowed |
| is_pii | BOOLEAN | DEFAULT FALSE | PII flag |
| sensitivity_label | VARCHAR(50) | | Sensitivity classification label |
| description | TEXT | | Column description |

**Unique:** (dataset_id, name)

---

## profiling_runs

Each execution of data profiling on a dataset.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | Target dataset |
| triggered_by | BIGINT | FK → users(id) | User who initiated (NULL for scheduled) |
| status | run_status | DEFAULT 'pending' | pending/running/completed/failed |
| started_at | TIMESTAMPTZ | | Run start time |
| completed_at | TIMESTAMPTZ | | Run completion time |
| row_count | BIGINT | | Total rows profiled |
| column_count | INT | | Total columns profiled |
| error_message | TEXT | | Error details if failed |
| run_metadata | JSONB | DEFAULT '{}' | Additional run configuration |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

---

## profiling_results

Individual metric results from a profiling run.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| run_id | BIGINT | FK → profiling_runs(id), ON DELETE CASCADE | Parent run |
| column_name | VARCHAR(255) | NOT NULL | Column this metric applies to |
| metric_name | profiling_metric | NOT NULL | null_count/null_pct/unique_count/unique_pct/min/max/mean/median/stddev/row_count/distinct_ratio/pattern_count |
| metric_value | NUMERIC | | The computed metric value |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

---

## schema_snapshots

Point-in-time schema captures for drift detection.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | |
| run_id | BIGINT | FK → profiling_runs(id) | Associated profiling run |
| snapshot | JSONB | NOT NULL | Full schema definition at capture time |
| diff_from_previous | JSONB | | Schema changes since last snapshot |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

---

## quality_rules

Data quality rule definitions.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | Target dataset |
| name | VARCHAR(255) | NOT NULL | Rule name |
| description | TEXT | | What the rule checks |
| rule_type | rule_type | NOT NULL | not_null/unique/range/regex/custom_sql/referential/freshness |
| column_name | VARCHAR(255) | | Target column (NULL for table-level rules) |
| expression | JSONB | NOT NULL, DEFAULT '{}' | Rule parameters (thresholds, patterns, SQL, etc.) |
| severity | severity_level | DEFAULT 'medium' | critical/high/medium/low |
| is_active | BOOLEAN | DEFAULT TRUE | Whether rule is enforced |
| created_by | BIGINT | FK → users(id) | Rule author |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

---

## rule_results

Outcome of evaluating a quality rule during a profiling run.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| rule_id | BIGINT | FK → quality_rules(id), ON DELETE CASCADE | The rule evaluated |
| run_id | BIGINT | FK → profiling_runs(id), ON DELETE CASCADE | The profiling run |
| passed | BOOLEAN | NOT NULL | Whether the rule passed |
| failed_count | INT | DEFAULT 0 | Number of rows that failed |
| failed_sample | JSONB | | Sample of failing rows (up to 10) |
| execution_time_ms | INT | | Rule evaluation time in milliseconds |
| created_at | TIMESTAMPTZ | NOT NULL, DEFAULT now() | |

---

## anomalies

Detected data anomalies (AI/ML or rule-based).

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | |
| run_id | BIGINT | FK → profiling_runs(id) | Detecting run |
| column_name | VARCHAR(255) | | Affected column |
| anomaly_type | anomaly_type | NOT NULL | null_spike/volume_drop/distribution_drift/schema_change/freshness_breach/duplicate_burst/category_shift |
| severity | severity_level | DEFAULT 'medium' | |
| score | NUMERIC | | Anomaly confidence score (0-1) |
| expected_value | VARCHAR(255) | | What was expected |
| actual_value | VARCHAR(255) | | What was observed |
| model_used | VARCHAR(100) | | ML model that detected it |
| model_justification | TEXT | | LLM-generated explanation of why this is anomalous |
| description | TEXT | | Human-readable description |
| status | anomaly_status | DEFAULT 'open' | open/acknowledged/resolved/false_positive |
| detected_at | TIMESTAMPTZ | DEFAULT now() | |
| resolved_at | TIMESTAMPTZ | | |
| resolved_by | BIGINT | FK → users(id) | |

---

## trust_scores

Per-run trust score with 6 DAMA-DMBOK dimension breakdown.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | |
| run_id | BIGINT | FK → profiling_runs(id) | Profiling run this score is based on |
| overall_score | NUMERIC(5,2) | NOT NULL | Weighted composite score (0-100) |
| completeness | NUMERIC(5,2) | | 100 - avg null percentage |
| validity | NUMERIC(5,2) | | Rule pass rate for validation rules |
| uniqueness | NUMERIC(5,2) | | Based on distinct ratio |
| timeliness | NUMERIC(5,2) | | Freshness rule compliance |
| consistency | NUMERIC(5,2) | | Referential integrity compliance |
| accuracy | NUMERIC(5,2) | | Overall rule pass rate proxy |
| weights | JSONB | | Dimension weights used for computation |
| computed_at | TIMESTAMPTZ | DEFAULT now() | |

---

## trust_score_history

Partitioned by month on `computed_at`. Same columns as trust_scores for efficient time-series queries. Partitions: 2025-01 through 2026-12.

---

## domain_trust_scores

Aggregated trust scores per business domain.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| domain | VARCHAR(50) | NOT NULL | Business domain |
| overall_score | NUMERIC(5,2) | NOT NULL | Average trust score across domain datasets |
| completeness–accuracy | NUMERIC(5,2) | | Average per dimension |
| dataset_count | INT | DEFAULT 0 | Number of datasets in domain |
| computed_at | TIMESTAMPTZ | DEFAULT now() | |

---

## incidents

Data quality incidents, optionally linked to anomalies.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| title | VARCHAR(500) | NOT NULL | Incident title |
| description | TEXT | | Detailed description |
| severity | severity_level | DEFAULT 'medium' | |
| status | incident_status | DEFAULT 'open' | open/investigating/mitigating/resolved/closed |
| source_anomaly_id | BIGINT | FK → anomalies(id) | Triggering anomaly |
| dataset_id | BIGINT | FK → datasets(id) | Affected dataset |
| assigned_to | BIGINT | FK → users(id) | Assigned responder |
| root_cause | TEXT | | Root cause analysis |
| llm_explanation | TEXT | | AI-generated incident explanation |
| resolution | TEXT | | How it was resolved |
| created_at | TIMESTAMPTZ | DEFAULT now() | |
| resolved_at | TIMESTAMPTZ | | |
| sla_deadline_at | TIMESTAMPTZ | | SLA breach deadline |

---

## incident_events

Timeline of actions on an incident.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| incident_id | BIGINT | FK → incidents(id), ON DELETE CASCADE | |
| event_type | incident_event_type | NOT NULL | created/assigned/commented/status_changed/resolved |
| actor_id | BIGINT | FK → users(id) | Who performed the action |
| details | JSONB | DEFAULT '{}' | Event-specific data |
| created_at | TIMESTAMPTZ | DEFAULT now() | |

---

## slo_definitions

Service Level Objective definitions for data quality.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| name | VARCHAR(255) | NOT NULL | SLO name |
| metric | slo_metric | NOT NULL | freshness_lag/trust_score/anomaly_rate/rule_pass_rate |
| target_value | NUMERIC | NOT NULL | Target to meet |
| warning_threshold | NUMERIC | NOT NULL | Warning level before breach |
| dataset_id | BIGINT | FK → datasets(id) | NULL = global SLO |
| period | slo_period | DEFAULT 'daily' | daily/weekly/monthly |
| created_at | TIMESTAMPTZ | DEFAULT now() | |

---

## scheduled_jobs

Configurable cron/interval-based job definitions.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| name | VARCHAR(255) | NOT NULL | Job name |
| job_type | job_type | NOT NULL | profiling/validation/report/alert_check |
| dataset_id | BIGINT | FK → datasets(id) | NULL = all datasets |
| schedule_cron | VARCHAR(100) | | Cron expression |
| schedule_interval | VARCHAR(50) | | Interval (e.g. '1 hour') |
| is_active | BOOLEAN | DEFAULT TRUE | |
| last_run_at | TIMESTAMPTZ | | |
| next_run_at | TIMESTAMPTZ | | |
| config | JSONB | DEFAULT '{}' | Job-specific configuration |
| created_by | BIGINT | FK → users(id) | |
| created_at | TIMESTAMPTZ | DEFAULT now() | |

---

## job_runs

Individual execution records for scheduled jobs.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| job_id | BIGINT | FK → scheduled_jobs(id), ON DELETE CASCADE | |
| status | run_status | DEFAULT 'pending' | pending/running/completed/failed |
| started_at | TIMESTAMPTZ | | |
| completed_at | TIMESTAMPTZ | | |
| result | JSONB | | Execution result data |
| error_message | TEXT | | Error if failed |

---

## reports / report_schedules

Generated reports and their delivery schedules.

**reports:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| name | VARCHAR(255) | NOT NULL | Report title |
| report_type | report_type | NOT NULL | trust_score/anomaly_summary/profiling_detail/compliance/custom |
| dataset_id | BIGINT | FK → datasets(id) | NULL = cross-dataset report |
| domain | VARCHAR(50) | | Filter by domain |
| format | report_format | DEFAULT 'html' | pdf/html/json |
| content_path | VARCHAR(500) | | Storage path for generated report |
| generated_by | BIGINT | FK → users(id) | |
| parameters | JSONB | DEFAULT '{}' | Report generation parameters |
| created_at | TIMESTAMPTZ | DEFAULT now() | |

**report_schedules:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| report_id | BIGINT | FK → reports(id), ON DELETE CASCADE | |
| schedule_cron | VARCHAR(100) | NOT NULL | Cron expression |
| recipients | JSONB | DEFAULT '[]' | Array of email addresses |
| is_active | BOOLEAN | DEFAULT TRUE | |
| last_sent_at | TIMESTAMPTZ | | |

---

## alert_rules / alerts

Metric-based alerting with configurable thresholds.

**alert_rules:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| name | VARCHAR(255) | NOT NULL | Alert rule name |
| dataset_id | BIGINT | FK → datasets(id) | NULL = global rule |
| metric | alert_metric | NOT NULL | trust_score/null_pct/row_count/freshness_lag/anomaly_count |
| operator | alert_operator | NOT NULL | lt/gt/eq/change_pct |
| threshold | NUMERIC | NOT NULL | Threshold value |
| severity | severity_level | DEFAULT 'medium' | |
| notification_channels | JSONB | DEFAULT '["email"]' | Array of: email, slack, webhook |
| is_active | BOOLEAN | DEFAULT TRUE | |
| created_by | BIGINT | FK → users(id) | |
| created_at | TIMESTAMPTZ | DEFAULT now() | |

**alerts:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| rule_id | BIGINT | FK → alert_rules(id), ON DELETE CASCADE | Triggering rule |
| dataset_id | BIGINT | FK → datasets(id) | |
| run_id | BIGINT | FK → profiling_runs(id) | |
| metric_value | NUMERIC | NOT NULL | Observed value |
| threshold_value | NUMERIC | NOT NULL | Rule threshold |
| message | TEXT | | Alert message |
| status | alert_status | DEFAULT 'fired' | fired/acknowledged/resolved |
| fired_at | TIMESTAMPTZ | DEFAULT now() | |
| acknowledged_at | TIMESTAMPTZ | | |
| acknowledged_by | BIGINT | FK → users(id) | |

---

## lineage_nodes / lineage_edges

Data lineage DAG for visualization.

**lineage_nodes:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id) | |
| node_type | lineage_node_type | NOT NULL | source/transform/destination |
| name | VARCHAR(255) | NOT NULL | Node display name |
| metadata | JSONB | DEFAULT '{}' | Additional node properties |

**lineage_edges:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| source_node_id | BIGINT | FK → lineage_nodes(id), ON DELETE CASCADE | |
| target_node_id | BIGINT | FK → lineage_nodes(id), ON DELETE CASCADE | |
| relationship_type | VARCHAR(100) | | Edge label |
| metadata | JSONB | DEFAULT '{}' | |

**Unique:** (source_node_id, target_node_id, relationship_type)

---

## audit_log

Append-only audit trail for all mutations.

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| user_id | BIGINT | FK → users(id) | Actor |
| action | audit_action | NOT NULL | create/update/delete/login/export/query |
| resource_type | VARCHAR(100) | NOT NULL | Table name |
| resource_id | BIGINT | | Row ID |
| old_values | JSONB | | Pre-change state (UPDATE/DELETE) |
| new_values | JSONB | | Post-change state (INSERT/UPDATE) |
| ip_address | INET | | Client IP |
| user_agent | TEXT | | Client user agent |
| created_at | TIMESTAMPTZ | DEFAULT now() | |

---

## classification_scans / classification_results

PII classification scan results.

**classification_scans:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| dataset_id | BIGINT | FK → datasets(id), ON DELETE CASCADE | |
| run_id | BIGINT | FK → profiling_runs(id) | Associated profiling run |
| status | scan_status | DEFAULT 'pending' | pending/running/completed/failed |
| started_at | TIMESTAMPTZ | | |
| completed_at | TIMESTAMPTZ | | |

**classification_results:**

| Column | Type | Constraints | Description |
|--------|------|-------------|-------------|
| id | BIGSERIAL | PK | |
| scan_id | BIGINT | FK → classification_scans(id), ON DELETE CASCADE | |
| column_name | VARCHAR(255) | NOT NULL | Column scanned |
| detected_type | pii_type | NOT NULL | email/phone/aadhaar/pan/ssn/credit_card/name/address/dob/ip/custom |
| confidence | NUMERIC | NOT NULL | Detection confidence (0-1) |
| sample_masked | VARCHAR(500) | | Masked sample value |
| is_confirmed | BOOLEAN | DEFAULT FALSE | Whether a steward confirmed the classification |

---

## Views

| View | Description |
|------|-------------|
| `v_latest_trust_scores` | Latest trust score per dataset with dimension breakdown |
| `v_dataset_health` | Datasets with latest run, trust score, anomaly count, rule pass rate |
| `v_domain_summary` | Domain-level aggregation of trust scores, dataset counts, anomaly counts |
| `v_active_incidents` | Open/investigating incidents with dataset, assignee, and SLA breach flag |
| `v_slo_status` | Current SLO compliance per definition (met/warning/breached) |
| `v_alert_summary` | Recent alerts with rule name, metric, dataset, and severity |
| `v_profiling_trends` | Profiling metrics over last 90 days per dataset |

## Functions

| Function | Description |
|----------|-------------|
| `fn_compute_trust_score(dataset_id, run_id)` | Computes trust score from profiling results and rule results, inserts into both trust_scores and trust_score_history |
| `fn_audit_trigger()` | Generic trigger function that logs INSERT/UPDATE/DELETE to audit_log with old/new values |
| `fn_update_domain_scores()` | Recomputes domain-level trust scores from latest per-dataset scores |
| `fn_check_slo_compliance(slo_id)` | Returns current SLO compliance status with current vs target values |
| `fn_set_updated_at()` | Trigger function that auto-updates updated_at on row modification |
