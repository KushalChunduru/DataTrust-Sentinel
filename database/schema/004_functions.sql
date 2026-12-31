-- DataTrust Sentinel — Functions and Triggers

-- =============================================================================
-- fn_compute_trust_score: compute trust score from profiling + rule results
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_compute_trust_score(
    p_dataset_id BIGINT,
    p_run_id BIGINT
) RETURNS BIGINT AS $$
DECLARE
    v_completeness NUMERIC(5,2);
    v_validity     NUMERIC(5,2);
    v_uniqueness   NUMERIC(5,2);
    v_timeliness   NUMERIC(5,2);
    v_consistency  NUMERIC(5,2);
    v_accuracy     NUMERIC(5,2);
    v_overall      NUMERIC(5,2);
    v_weights      JSONB;
    v_score_id     BIGINT;
    v_total_cols   INT;
    v_null_pass    NUMERIC;
    v_unique_pass  NUMERIC;
    v_rule_pass    NUMERIC;
    v_rule_total   INT;
BEGIN
    v_weights := '{"completeness":0.20,"validity":0.20,"uniqueness":0.15,"timeliness":0.15,"consistency":0.15,"accuracy":0.15}'::JSONB;

    SELECT COUNT(DISTINCT column_name) INTO v_total_cols
    FROM profiling_results WHERE run_id = p_run_id;

    IF v_total_cols = 0 THEN
        RAISE EXCEPTION 'No profiling results for run %', p_run_id;
    END IF;

    -- Completeness: 100 - avg(null_pct)
    SELECT 100.0 - COALESCE(AVG(metric_value), 0) INTO v_completeness
    FROM profiling_results
    WHERE run_id = p_run_id AND metric_name = 'null_pct';

    -- Uniqueness: avg(unique_pct) or distinct_ratio
    SELECT COALESCE(AVG(metric_value), 100.0) * 100 INTO v_uniqueness
    FROM profiling_results
    WHERE run_id = p_run_id AND metric_name = 'distinct_ratio';
    v_uniqueness := LEAST(v_uniqueness, 100.0);

    -- Validity: rule pass rate for range/regex/custom_sql rules
    SELECT COUNT(*) FILTER (WHERE rr.passed),
           COUNT(*)
    INTO v_null_pass, v_rule_total
    FROM rule_results rr
    JOIN quality_rules qr ON qr.id = rr.rule_id
    WHERE rr.run_id = p_run_id
      AND qr.dataset_id = p_dataset_id
      AND qr.rule_type IN ('range', 'regex', 'custom_sql');

    IF v_rule_total > 0 THEN
        v_validity := 100.0 * v_null_pass / v_rule_total;
    ELSE
        v_validity := 95.0; -- default if no validation rules
    END IF;

    -- Timeliness: check freshness rules
    SELECT COUNT(*) FILTER (WHERE rr.passed),
           COUNT(*)
    INTO v_null_pass, v_rule_total
    FROM rule_results rr
    JOIN quality_rules qr ON qr.id = rr.rule_id
    WHERE rr.run_id = p_run_id
      AND qr.dataset_id = p_dataset_id
      AND qr.rule_type = 'freshness';

    IF v_rule_total > 0 THEN
        v_timeliness := 100.0 * v_null_pass / v_rule_total;
    ELSE
        v_timeliness := 90.0;
    END IF;

    -- Consistency: referential integrity rules
    SELECT COUNT(*) FILTER (WHERE rr.passed),
           COUNT(*)
    INTO v_null_pass, v_rule_total
    FROM rule_results rr
    JOIN quality_rules qr ON qr.id = rr.rule_id
    WHERE rr.run_id = p_run_id
      AND qr.dataset_id = p_dataset_id
      AND qr.rule_type = 'referential';

    IF v_rule_total > 0 THEN
        v_consistency := 100.0 * v_null_pass / v_rule_total;
    ELSE
        v_consistency := 90.0;
    END IF;

    -- Accuracy: overall rule pass rate as proxy
    SELECT COUNT(*) FILTER (WHERE rr.passed),
           COUNT(*)
    INTO v_null_pass, v_rule_total
    FROM rule_results rr
    JOIN quality_rules qr ON qr.id = rr.rule_id
    WHERE rr.run_id = p_run_id
      AND qr.dataset_id = p_dataset_id;

    IF v_rule_total > 0 THEN
        v_accuracy := 100.0 * v_null_pass / v_rule_total;
    ELSE
        v_accuracy := 90.0;
    END IF;

    -- Weighted overall
    v_overall := ROUND(
        v_completeness * (v_weights->>'completeness')::NUMERIC +
        v_validity     * (v_weights->>'validity')::NUMERIC +
        v_uniqueness   * (v_weights->>'uniqueness')::NUMERIC +
        v_timeliness   * (v_weights->>'timeliness')::NUMERIC +
        v_consistency  * (v_weights->>'consistency')::NUMERIC +
        v_accuracy     * (v_weights->>'accuracy')::NUMERIC,
        2
    );

    INSERT INTO trust_scores (
        dataset_id, run_id, overall_score,
        completeness, validity, uniqueness,
        timeliness, consistency, accuracy,
        weights, computed_at
    ) VALUES (
        p_dataset_id, p_run_id, v_overall,
        v_completeness, v_validity, v_uniqueness,
        v_timeliness, v_consistency, v_accuracy,
        v_weights, now()
    ) RETURNING id INTO v_score_id;

    -- Also insert into partitioned history
    INSERT INTO trust_score_history (
        dataset_id, run_id, overall_score,
        completeness, validity, uniqueness,
        timeliness, consistency, accuracy,
        weights, computed_at
    ) VALUES (
        p_dataset_id, p_run_id, v_overall,
        v_completeness, v_validity, v_uniqueness,
        v_timeliness, v_consistency, v_accuracy,
        v_weights, now()
    );

    RETURN v_score_id;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- fn_audit_trigger: generic audit trigger function
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_audit_trigger()
RETURNS TRIGGER AS $$
DECLARE
    v_action audit_action;
    v_old JSONB;
    v_new JSONB;
    v_user_id BIGINT;
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_action := 'create';
        v_old := NULL;
        v_new := to_jsonb(NEW);
        v_user_id := CASE WHEN TG_TABLE_NAME = 'users' THEN NEW.id
                          ELSE current_setting('app.current_user_id', TRUE)::BIGINT END;
    ELSIF TG_OP = 'UPDATE' THEN
        v_action := 'update';
        v_old := to_jsonb(OLD);
        v_new := to_jsonb(NEW);
        v_user_id := current_setting('app.current_user_id', TRUE)::BIGINT;
    ELSIF TG_OP = 'DELETE' THEN
        v_action := 'delete';
        v_old := to_jsonb(OLD);
        v_new := NULL;
        v_user_id := current_setting('app.current_user_id', TRUE)::BIGINT;
    END IF;

    INSERT INTO audit_log (user_id, action, resource_type, resource_id, old_values, new_values)
    VALUES (
        v_user_id,
        v_action,
        TG_TABLE_NAME,
        CASE WHEN TG_OP = 'DELETE' THEN (OLD.id)::BIGINT ELSE (NEW.id)::BIGINT END,
        v_old,
        v_new
    );

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Attach audit triggers to key tables
CREATE TRIGGER trg_audit_data_sources
    AFTER INSERT OR UPDATE OR DELETE ON data_sources
    FOR EACH ROW EXECUTE FUNCTION fn_audit_trigger();

CREATE TRIGGER trg_audit_datasets
    AFTER INSERT OR UPDATE OR DELETE ON datasets
    FOR EACH ROW EXECUTE FUNCTION fn_audit_trigger();

CREATE TRIGGER trg_audit_quality_rules
    AFTER INSERT OR UPDATE OR DELETE ON quality_rules
    FOR EACH ROW EXECUTE FUNCTION fn_audit_trigger();

CREATE TRIGGER trg_audit_incidents
    AFTER INSERT OR UPDATE OR DELETE ON incidents
    FOR EACH ROW EXECUTE FUNCTION fn_audit_trigger();

CREATE TRIGGER trg_audit_alert_rules
    AFTER INSERT OR UPDATE OR DELETE ON alert_rules
    FOR EACH ROW EXECUTE FUNCTION fn_audit_trigger();

CREATE TRIGGER trg_audit_scheduled_jobs
    AFTER INSERT OR UPDATE OR DELETE ON scheduled_jobs
    FOR EACH ROW EXECUTE FUNCTION fn_audit_trigger();

-- =============================================================================
-- fn_update_domain_scores: recompute domain-level trust scores
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_update_domain_scores()
RETURNS VOID AS $$
BEGIN
    INSERT INTO domain_trust_scores (
        domain, overall_score, completeness, validity,
        uniqueness, timeliness, consistency, accuracy,
        dataset_count, computed_at
    )
    SELECT
        d.domain::VARCHAR,
        ROUND(AVG(ts.overall_score), 2),
        ROUND(AVG(ts.completeness), 2),
        ROUND(AVG(ts.validity), 2),
        ROUND(AVG(ts.uniqueness), 2),
        ROUND(AVG(ts.timeliness), 2),
        ROUND(AVG(ts.consistency), 2),
        ROUND(AVG(ts.accuracy), 2),
        COUNT(DISTINCT d.id)::INT,
        now()
    FROM datasets d
    JOIN LATERAL (
        SELECT * FROM trust_scores ts2
        WHERE ts2.dataset_id = d.id
        ORDER BY ts2.computed_at DESC
        LIMIT 1
    ) ts ON TRUE
    WHERE d.domain IS NOT NULL
    GROUP BY d.domain;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- fn_check_slo_compliance: check if a specific SLO is met
-- =============================================================================

CREATE OR REPLACE FUNCTION fn_check_slo_compliance(p_slo_id BIGINT)
RETURNS TABLE (
    slo_name        VARCHAR,
    metric          slo_metric,
    target_value    NUMERIC,
    current_value   NUMERIC,
    is_compliant    BOOLEAN,
    is_warning      BOOLEAN
) AS $$
DECLARE
    v_slo slo_definitions%ROWTYPE;
    v_current NUMERIC;
    v_interval INTERVAL;
BEGIN
    SELECT * INTO v_slo FROM slo_definitions WHERE id = p_slo_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'SLO % not found', p_slo_id;
    END IF;

    v_interval := CASE v_slo.period
        WHEN 'daily' THEN INTERVAL '1 day'
        WHEN 'weekly' THEN INTERVAL '7 days'
        WHEN 'monthly' THEN INTERVAL '30 days'
    END;

    CASE v_slo.metric
        WHEN 'trust_score' THEN
            SELECT ts.overall_score INTO v_current
            FROM trust_scores ts
            WHERE (v_slo.dataset_id IS NULL OR ts.dataset_id = v_slo.dataset_id)
            ORDER BY ts.computed_at DESC LIMIT 1;

        WHEN 'anomaly_rate' THEN
            SELECT COUNT(*)::NUMERIC INTO v_current
            FROM anomalies a
            WHERE a.status = 'open'
              AND (v_slo.dataset_id IS NULL OR a.dataset_id = v_slo.dataset_id)
              AND a.detected_at >= now() - v_interval;

        WHEN 'rule_pass_rate' THEN
            SELECT CASE WHEN COUNT(*) > 0
                        THEN 100.0 * COUNT(*) FILTER (WHERE rr.passed) / COUNT(*)
                        ELSE NULL END INTO v_current
            FROM rule_results rr
            JOIN quality_rules qr ON qr.id = rr.rule_id
            WHERE (v_slo.dataset_id IS NULL OR qr.dataset_id = v_slo.dataset_id)
              AND rr.created_at >= now() - v_interval;

        WHEN 'freshness_lag' THEN
            SELECT EXTRACT(EPOCH FROM now() - MAX(pr.completed_at))::NUMERIC INTO v_current
            FROM profiling_runs pr
            WHERE (v_slo.dataset_id IS NULL OR pr.dataset_id = v_slo.dataset_id)
              AND pr.status = 'completed';
    END CASE;

    RETURN QUERY SELECT
        v_slo.name,
        v_slo.metric,
        v_slo.target_value,
        v_current,
        CASE v_slo.metric
            WHEN 'anomaly_rate' THEN v_current <= v_slo.target_value
            WHEN 'freshness_lag' THEN v_current <= v_slo.target_value
            ELSE v_current >= v_slo.target_value
        END,
        CASE v_slo.metric
            WHEN 'anomaly_rate' THEN v_current <= v_slo.warning_threshold
            WHEN 'freshness_lag' THEN v_current <= v_slo.warning_threshold
            ELSE v_current >= v_slo.warning_threshold
        END;
END;
$$ LANGUAGE plpgsql;
