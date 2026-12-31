-- DataTrust Sentinel — Views

-- =============================================================================
-- v_latest_trust_scores: latest trust score per dataset
-- =============================================================================

CREATE OR REPLACE VIEW v_latest_trust_scores AS
SELECT DISTINCT ON (ts.dataset_id)
    ts.id,
    ts.dataset_id,
    d.name AS dataset_name,
    d.domain,
    ts.overall_score,
    ts.completeness,
    ts.validity,
    ts.uniqueness,
    ts.timeliness,
    ts.consistency,
    ts.accuracy,
    ts.weights,
    ts.computed_at
FROM trust_scores ts
JOIN datasets d ON d.id = ts.dataset_id
ORDER BY ts.dataset_id, ts.computed_at DESC;

-- =============================================================================
-- v_dataset_health: datasets with latest run, trust score, anomaly count, pass rate
-- =============================================================================

CREATE OR REPLACE VIEW v_dataset_health AS
WITH latest_run AS (
    SELECT DISTINCT ON (dataset_id)
        id AS run_id,
        dataset_id,
        status AS run_status,
        started_at AS last_run_at,
        row_count,
        column_count
    FROM profiling_runs
    ORDER BY dataset_id, created_at DESC
),
latest_trust AS (
    SELECT DISTINCT ON (dataset_id)
        dataset_id,
        overall_score,
        computed_at AS score_computed_at
    FROM trust_scores
    ORDER BY dataset_id, computed_at DESC
),
open_anomalies AS (
    SELECT dataset_id, COUNT(*) AS anomaly_count
    FROM anomalies
    WHERE status = 'open'
    GROUP BY dataset_id
),
rule_pass_rates AS (
    SELECT
        qr.dataset_id,
        COUNT(*) FILTER (WHERE rr.passed) AS rules_passed,
        COUNT(*) AS rules_total
    FROM rule_results rr
    JOIN quality_rules qr ON qr.id = rr.rule_id
    WHERE rr.run_id = (
        SELECT id FROM profiling_runs pr
        WHERE pr.dataset_id = qr.dataset_id
        ORDER BY pr.created_at DESC LIMIT 1
    )
    GROUP BY qr.dataset_id
)
SELECT
    d.id AS dataset_id,
    d.name,
    d.domain,
    d.sensitivity_level,
    ds.name AS source_name,
    ds.type AS source_type,
    lr.run_status AS last_run_status,
    lr.last_run_at,
    lr.row_count,
    lr.column_count,
    lt.overall_score AS trust_score,
    lt.score_computed_at,
    COALESCE(oa.anomaly_count, 0) AS open_anomaly_count,
    rpr.rules_passed,
    rpr.rules_total,
    CASE WHEN rpr.rules_total > 0
         THEN ROUND(100.0 * rpr.rules_passed / rpr.rules_total, 1)
         ELSE NULL END AS rule_pass_pct
FROM datasets d
JOIN data_sources ds ON ds.id = d.source_id
LEFT JOIN latest_run lr ON lr.dataset_id = d.id
LEFT JOIN latest_trust lt ON lt.dataset_id = d.id
LEFT JOIN open_anomalies oa ON oa.dataset_id = d.id
LEFT JOIN rule_pass_rates rpr ON rpr.dataset_id = d.id;

-- =============================================================================
-- v_domain_summary: domain-level aggregation
-- =============================================================================

CREATE OR REPLACE VIEW v_domain_summary AS
WITH latest_scores AS (
    SELECT DISTINCT ON (dataset_id)
        dataset_id, overall_score, completeness, validity,
        uniqueness, timeliness, consistency, accuracy
    FROM trust_scores
    ORDER BY dataset_id, computed_at DESC
),
open_anomalies AS (
    SELECT d.domain, COUNT(*) AS anomaly_count
    FROM anomalies a
    JOIN datasets d ON d.id = a.dataset_id
    WHERE a.status = 'open' AND d.domain IS NOT NULL
    GROUP BY d.domain
)
SELECT
    d.domain,
    COUNT(DISTINCT d.id) AS dataset_count,
    ROUND(AVG(ls.overall_score), 2) AS avg_trust_score,
    ROUND(AVG(ls.completeness), 2) AS avg_completeness,
    ROUND(AVG(ls.validity), 2) AS avg_validity,
    ROUND(AVG(ls.uniqueness), 2) AS avg_uniqueness,
    ROUND(AVG(ls.timeliness), 2) AS avg_timeliness,
    ROUND(AVG(ls.consistency), 2) AS avg_consistency,
    ROUND(AVG(ls.accuracy), 2) AS avg_accuracy,
    COALESCE(oa.anomaly_count, 0) AS open_anomaly_count
FROM datasets d
LEFT JOIN latest_scores ls ON ls.dataset_id = d.id
LEFT JOIN open_anomalies oa ON oa.domain = d.domain
WHERE d.domain IS NOT NULL
GROUP BY d.domain, oa.anomaly_count;

-- =============================================================================
-- v_active_incidents: open/investigating incidents
-- =============================================================================

CREATE OR REPLACE VIEW v_active_incidents AS
SELECT
    i.id,
    i.title,
    i.description,
    i.severity,
    i.status,
    i.created_at,
    i.sla_deadline_at,
    d.name AS dataset_name,
    d.domain,
    u.name AS assigned_to_name,
    u.email AS assigned_to_email,
    a.anomaly_type AS source_anomaly_type,
    a.column_name AS anomaly_column,
    i.llm_explanation,
    CASE WHEN i.sla_deadline_at < now() THEN TRUE ELSE FALSE END AS sla_breached
FROM incidents i
LEFT JOIN datasets d ON d.id = i.dataset_id
LEFT JOIN users u ON u.id = i.assigned_to
LEFT JOIN anomalies a ON a.id = i.source_anomaly_id
WHERE i.status IN ('open', 'investigating', 'mitigating');

-- =============================================================================
-- v_slo_status: current SLO compliance
-- =============================================================================

CREATE OR REPLACE VIEW v_slo_status AS
WITH current_values AS (
    SELECT
        s.id AS slo_id,
        s.name,
        s.metric,
        s.target_value,
        s.warning_threshold,
        s.period,
        d.name AS dataset_name,
        CASE s.metric
            WHEN 'trust_score' THEN (
                SELECT overall_score FROM trust_scores ts
                WHERE (s.dataset_id IS NULL OR ts.dataset_id = s.dataset_id)
                ORDER BY computed_at DESC LIMIT 1
            )
            WHEN 'anomaly_rate' THEN (
                SELECT COUNT(*)::NUMERIC FROM anomalies an
                WHERE an.status = 'open'
                AND (s.dataset_id IS NULL OR an.dataset_id = s.dataset_id)
                AND an.detected_at >= now() - INTERVAL '1 day' * CASE s.period
                    WHEN 'daily' THEN 1 WHEN 'weekly' THEN 7 WHEN 'monthly' THEN 30
                END
            )
            WHEN 'rule_pass_rate' THEN (
                SELECT CASE WHEN COUNT(*) > 0
                    THEN 100.0 * COUNT(*) FILTER (WHERE rr.passed) / COUNT(*)
                    ELSE NULL END
                FROM rule_results rr
                JOIN quality_rules qr ON qr.id = rr.rule_id
                WHERE (s.dataset_id IS NULL OR qr.dataset_id = s.dataset_id)
                AND rr.created_at >= now() - INTERVAL '1 day' * CASE s.period
                    WHEN 'daily' THEN 1 WHEN 'weekly' THEN 7 WHEN 'monthly' THEN 30
                END
            )
            ELSE NULL
        END AS current_value
    FROM slo_definitions s
    LEFT JOIN datasets d ON d.id = s.dataset_id
)
SELECT
    slo_id,
    name,
    metric,
    target_value,
    warning_threshold,
    period,
    dataset_name,
    current_value,
    CASE
        WHEN current_value IS NULL THEN 'unknown'
        WHEN metric IN ('trust_score', 'rule_pass_rate') AND current_value >= target_value THEN 'met'
        WHEN metric IN ('trust_score', 'rule_pass_rate') AND current_value >= warning_threshold THEN 'warning'
        WHEN metric = 'anomaly_rate' AND current_value <= target_value THEN 'met'
        WHEN metric = 'anomaly_rate' AND current_value <= warning_threshold THEN 'warning'
        ELSE 'breached'
    END AS compliance_status
FROM current_values;

-- =============================================================================
-- v_alert_summary: recent alerts with rule and dataset info
-- =============================================================================

CREATE OR REPLACE VIEW v_alert_summary AS
SELECT
    al.id AS alert_id,
    al.status,
    al.metric_value,
    al.threshold_value,
    al.message,
    al.fired_at,
    al.acknowledged_at,
    ar.name AS rule_name,
    ar.metric,
    ar.operator,
    ar.severity,
    d.name AS dataset_name,
    d.domain,
    u.name AS acknowledged_by_name
FROM alerts al
JOIN alert_rules ar ON ar.id = al.rule_id
LEFT JOIN datasets d ON d.id = al.dataset_id
LEFT JOIN users u ON u.id = al.acknowledged_by
ORDER BY al.fired_at DESC;

-- =============================================================================
-- v_profiling_trends: profiling metrics over last 90 days
-- =============================================================================

CREATE OR REPLACE VIEW v_profiling_trends AS
SELECT
    d.id AS dataset_id,
    d.name AS dataset_name,
    pr.id AS run_id,
    pr.started_at AS run_date,
    pr.row_count,
    pr.column_count,
    pr.status AS run_status,
    res.column_name,
    res.metric_name,
    res.metric_value
FROM profiling_runs pr
JOIN datasets d ON d.id = pr.dataset_id
JOIN profiling_results res ON res.run_id = pr.id
WHERE pr.started_at >= now() - INTERVAL '90 days'
  AND pr.status = 'completed';
