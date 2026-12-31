-- Seed: Datasets (10 across 4 domains)

INSERT INTO datasets (source_id, name, table_name, schema_name, description, domain, sensitivity_level, owner_id) VALUES
-- Finance domain (source: PostgreSQL)
(1, 'Transactions',     'transactions',  'public', 'Daily financial transactions',              'finance', 'confidential', 1),
(1, 'Accounts',         'accounts',      'public', 'Customer bank accounts',                    'finance', 'restricted',   1),
(1, 'Payments',         'payments',      'public', 'Payment processing records',                'finance', 'confidential', 2),

-- Sales domain (source: CSV)
(2, 'Orders',           'orders',        'public', 'Customer order history',                    'sales',   'internal',     3),
(2, 'Order Items',      'order_items',   'public', 'Individual line items per order',            'sales',   'internal',     3),
(2, 'Customers',        'customers',     'public', 'Customer master data with PII',             'sales',   'restricted',   3),

-- HR domain (source: PostgreSQL)
(1, 'Employees',        'employees',     'hr',     'Employee records including PII',             'hr',      'restricted',   1),
(1, 'Branches',         'branches',      'public', 'Company branch/office locations',            'hr',      'public',       4),

-- Operations domain (source: S3)
(3, 'Shipments',        'shipments',     NULL,     'Logistics and shipment tracking',            'ops',     'internal',     2),
(3, 'Suppliers',        'suppliers',     NULL,     'Supplier master data and contracts',         'ops',     'confidential', 2);
