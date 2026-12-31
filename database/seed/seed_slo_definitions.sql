-- Seed: SLO Definitions (5 SLOs)

INSERT INTO slo_definitions (name, metric, target_value, warning_threshold, dataset_id, period) VALUES
('Global Trust Score',              'trust_score',    85.0,  75.0,  NULL, 'daily'),
('Transactions Trust Score',        'trust_score',    90.0,  80.0,  1,    'daily'),
('Daily Anomaly Rate',              'anomaly_rate',   5.0,   10.0,  NULL, 'daily'),
('Weekly Rule Pass Rate',           'rule_pass_rate', 95.0,  90.0,  NULL, 'weekly'),
('Transactions Freshness SLO',      'freshness_lag',  86400, 43200, 1,    'daily');
