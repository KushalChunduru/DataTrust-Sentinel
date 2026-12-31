-- Seed: Alert Rules (8 rules)

INSERT INTO alert_rules (name, dataset_id, metric, operator, threshold, severity, notification_channels, created_by) VALUES
('Trust score critical drop',       NULL, 'trust_score',   'lt',         60.0,  'critical', '["email","slack"]',       1),
('Trust score warning',             NULL, 'trust_score',   'lt',         75.0,  'high',     '["email"]',               1),
('Transactions null spike',         1,    'null_pct',      'gt',         5.0,   'high',     '["email","slack"]',       1),
('Row count drop',                  1,    'row_count',     'change_pct', -20.0, 'critical', '["email","slack","webhook"]', 1),
('Orders freshness breach',         4,    'freshness_lag', 'gt',         86400, 'high',     '["email"]',               3),
('Customer null spike',             6,    'null_pct',      'gt',         3.0,   'medium',   '["email"]',               3),
('Anomaly count surge',             NULL, 'anomaly_count', 'gt',         20.0,  'high',     '["email","slack"]',       1),
('Shipments row count drop',        9,    'row_count',     'change_pct', -30.0, 'medium',   '["email"]',               2);
