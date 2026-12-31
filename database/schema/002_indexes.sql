-- DataTrust Sentinel — Indexes
-- Composite, GIN, partial, and unique indexes

-- =============================================================================
-- Composite indexes on (dataset_id, created_at) for run-related tables
-- =============================================================================

CREATE INDEX idx_profiling_runs_dataset_created
    ON profiling_runs (dataset_id, created_at DESC);

CREATE INDEX idx_profiling_results_run_id
    ON profiling_results (run_id, metric_name);

CREATE INDEX idx_rule_results_rule_run
    ON rule_results (rule_id, run_id);

CREATE INDEX idx_rule_results_run_id
    ON rule_results (run_id);

CREATE INDEX idx_anomalies_dataset_detected
    ON anomalies (dataset_id, detected_at DESC);

CREATE INDEX idx_trust_scores_dataset_computed
    ON trust_scores (dataset_id, computed_at DESC);

CREATE INDEX idx_trust_score_history_dataset_computed
    ON trust_score_history (dataset_id, computed_at DESC);

CREATE INDEX idx_domain_trust_scores_domain_computed
    ON domain_trust_scores (domain, computed_at DESC);

CREATE INDEX idx_incidents_dataset_created
    ON incidents (dataset_id, created_at DESC);

CREATE INDEX idx_incident_events_incident
    ON incident_events (incident_id, created_at);

CREATE INDEX idx_alerts_dataset_fired
    ON alerts (dataset_id, fired_at DESC);

CREATE INDEX idx_alerts_rule_fired
    ON alerts (rule_id, fired_at DESC);

CREATE INDEX idx_job_runs_job_id
    ON job_runs (job_id, started_at DESC);

CREATE INDEX idx_audit_log_created
    ON audit_log (created_at DESC);

CREATE INDEX idx_audit_log_user
    ON audit_log (user_id, created_at DESC);

CREATE INDEX idx_audit_log_resource
    ON audit_log (resource_type, resource_id);

CREATE INDEX idx_classification_results_scan
    ON classification_results (scan_id);

CREATE INDEX idx_schema_snapshots_dataset
    ON schema_snapshots (dataset_id, created_at DESC);

CREATE INDEX idx_dataset_columns_dataset
    ON dataset_columns (dataset_id);

CREATE INDEX idx_lineage_edges_source
    ON lineage_edges (source_node_id);

CREATE INDEX idx_lineage_edges_target
    ON lineage_edges (target_node_id);

CREATE INDEX idx_lineage_nodes_dataset
    ON lineage_nodes (dataset_id);

-- =============================================================================
-- GIN indexes on JSONB columns
-- =============================================================================

CREATE INDEX idx_data_sources_config_gin
    ON data_sources USING GIN (connection_config);

CREATE INDEX idx_schema_snapshots_snapshot_gin
    ON schema_snapshots USING GIN (snapshot);

CREATE INDEX idx_profiling_runs_metadata_gin
    ON profiling_runs USING GIN (run_metadata);

CREATE INDEX idx_quality_rules_expression_gin
    ON quality_rules USING GIN (expression);

CREATE INDEX idx_scheduled_jobs_config_gin
    ON scheduled_jobs USING GIN (config);

CREATE INDEX idx_alert_rules_channels_gin
    ON alert_rules USING GIN (notification_channels);

CREATE INDEX idx_lineage_nodes_metadata_gin
    ON lineage_nodes USING GIN (metadata);

-- =============================================================================
-- Partial indexes for active/open queries
-- =============================================================================

CREATE INDEX idx_anomalies_open
    ON anomalies (dataset_id, severity)
    WHERE status = 'open';

CREATE INDEX idx_incidents_active
    ON incidents (severity, created_at DESC)
    WHERE status IN ('open', 'investigating', 'mitigating');

CREATE INDEX idx_alerts_fired
    ON alerts (fired_at DESC)
    WHERE status = 'fired';

CREATE INDEX idx_scheduled_jobs_active
    ON scheduled_jobs (next_run_at)
    WHERE is_active = TRUE;

CREATE INDEX idx_quality_rules_active
    ON quality_rules (dataset_id)
    WHERE is_active = TRUE;

CREATE INDEX idx_profiling_runs_running
    ON profiling_runs (started_at)
    WHERE status IN ('pending', 'running');

CREATE INDEX idx_data_sources_active
    ON data_sources (type)
    WHERE status = 'active';

-- =============================================================================
-- Unique constraints
-- =============================================================================

CREATE UNIQUE INDEX idx_dataset_columns_unique
    ON dataset_columns (dataset_id, name);

CREATE UNIQUE INDEX idx_datasets_source_table
    ON datasets (source_id, schema_name, table_name)
    WHERE table_name IS NOT NULL;

CREATE UNIQUE INDEX idx_lineage_edges_unique
    ON lineage_edges (source_node_id, target_node_id, relationship_type);
