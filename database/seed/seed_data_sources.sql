-- Seed: Data Sources (3 sample sources)

INSERT INTO data_sources (name, type, connection_config, status, created_by) VALUES
(
    'Production PostgreSQL',
    'postgresql',
    '{"host":"postgres-src","port":5433,"database":"source_db","username":"src_readonly","ssl":true}',
    'active',
    1
),
(
    'Sales CSV Export',
    'csv',
    '{"path":"/data/exports/sales/","delimiter":",","encoding":"utf-8","has_header":true}',
    'active',
    1
),
(
    'Data Lake S3',
    's3',
    '{"bucket":"datatrust-lake","region":"ap-south-1","prefix":"raw/","format":"parquet"}',
    'active',
    2
);
