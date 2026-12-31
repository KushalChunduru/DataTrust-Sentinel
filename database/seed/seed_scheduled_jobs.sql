-- Seed: Scheduled Jobs (3 jobs)

INSERT INTO scheduled_jobs (name, job_type, dataset_id, schedule_cron, schedule_interval, is_active, config, created_by) VALUES
(
    'Daily Profiling - All Datasets',
    'profiling',
    NULL,
    '0 2 * * *',
    NULL,
    TRUE,
    '{"scope":"all_active","timeout_minutes":60,"parallel_workers":4}',
    1
),
(
    'Weekly Trust Score Report',
    'report',
    NULL,
    '0 8 * * 1',
    NULL,
    TRUE,
    '{"report_type":"trust_score","format":"pdf","recipients":["admin@datatrust.local","steward@datatrust.local"]}',
    1
),
(
    'Hourly Alert Check',
    'alert_check',
    NULL,
    NULL,
    '1 hour',
    TRUE,
    '{"check_all_active_rules":true,"notification_cooldown_minutes":60}',
    1
);
