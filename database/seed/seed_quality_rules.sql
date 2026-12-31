-- Seed: Quality Rules (20 rules across various types)

INSERT INTO quality_rules (dataset_id, name, description, rule_type, column_name, expression, severity, created_by) VALUES
-- NOT NULL rules
(1, 'Transaction amount not null',    'Amount must be present',                    'not_null',    'amount',         '{"column":"amount"}',                                           'critical', 1),
(2, 'Account number not null',        'Account number is required',                'not_null',    'account_number', '{"column":"account_number"}',                                   'critical', 1),
(6, 'Customer email not null',        'Customer must have email',                  'not_null',    'email',          '{"column":"email"}',                                            'high',     3),
(7, 'Employee ID not null',           'Employee ID required',                      'not_null',    'employee_id',    '{"column":"employee_id"}',                                      'critical', 1),

-- UNIQUE rules
(2, 'Unique account numbers',         'Account numbers must be unique',            'unique',      'account_number', '{"column":"account_number"}',                                   'critical', 1),
(6, 'Unique customer email',          'Emails must be unique per customer',        'unique',      'email',          '{"column":"email"}',                                            'high',     3),
(7, 'Unique employee ID',             'Employee IDs must be unique',               'unique',      'employee_id',    '{"column":"employee_id"}',                                      'critical', 1),

-- RANGE rules
(1, 'Transaction amount positive',    'Amount must be > 0',                        'range',       'amount',         '{"column":"amount","min":0.01,"max":10000000}',                 'high',     1),
(4, 'Order total in range',           'Order total between 1 and 5000000',         'range',       'total',          '{"column":"total","min":1,"max":5000000}',                      'medium',   3),
(3, 'Payment amount range',           'Payments between 0.01 and 1000000',         'range',       'amount',         '{"column":"amount","min":0.01,"max":1000000}',                  'high',     2),

-- REGEX rules
(6, 'Valid customer email format',    'Email must match standard format',          'regex',       'email',          '{"column":"email","pattern":"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\\\\.[a-zA-Z]{2,}$"}', 'medium', 3),
(6, 'Valid phone format',             'Phone must be 10+ digits',                  'regex',       'phone',          '{"column":"phone","pattern":"^\\\\+?[0-9]{10,15}$"}',           'low',      3),
(7, 'Valid PAN format',               'PAN must match AAAAA9999A pattern',         'regex',       'pan_number',     '{"column":"pan_number","pattern":"^[A-Z]{5}[0-9]{4}[A-Z]$"}',  'high',     1),

-- CUSTOM SQL rules
(1, 'No duplicate transactions',      'No exact duplicate rows in same minute',    'custom_sql',  NULL,             '{"sql":"SELECT COUNT(*) FROM (SELECT amount, account_id, created_at::date, COUNT(*) FROM transactions GROUP BY 1,2,3 HAVING COUNT(*)>1) t","expected":"0"}', 'critical', 1),
(4, 'Orders have items',              'Every order must have at least one item',   'custom_sql',  NULL,             '{"sql":"SELECT COUNT(*) FROM orders o LEFT JOIN order_items oi ON oi.order_id=o.id WHERE oi.id IS NULL","expected":"0"}', 'high', 3),

-- REFERENTIAL rules
(5, 'Order items reference orders',   'All order_items must reference valid order','referential', 'order_id',       '{"source_column":"order_id","target_table":"orders","target_column":"id"}', 'critical', 3),
(3, 'Payments reference accounts',    'Payments must reference valid accounts',    'referential', 'account_id',     '{"source_column":"account_id","target_table":"accounts","target_column":"id"}', 'critical', 2),

-- FRESHNESS rules
(1, 'Transactions freshness',         'Transactions updated within last 24h',      'freshness',   'created_at',     '{"column":"created_at","max_age_hours":24}',                    'critical', 1),
(9, 'Shipments freshness',            'Shipment data updated within 48h',          'freshness',   'updated_at',     '{"column":"updated_at","max_age_hours":48}',                    'high',     2),
(4, 'Orders freshness',               'Orders updated within last 24h',            'freshness',   'created_at',     '{"column":"created_at","max_age_hours":24}',                    'medium',   3);
