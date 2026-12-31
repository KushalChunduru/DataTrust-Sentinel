-- Init script: seed data for development

\i /docker-entrypoint-initdb.d/seed/seed_users.sql
\i /docker-entrypoint-initdb.d/seed/seed_data_sources.sql
\i /docker-entrypoint-initdb.d/seed/seed_datasets.sql
\i /docker-entrypoint-initdb.d/seed/seed_quality_rules.sql
\i /docker-entrypoint-initdb.d/seed/seed_slo_definitions.sql
\i /docker-entrypoint-initdb.d/seed/seed_alert_rules.sql
\i /docker-entrypoint-initdb.d/seed/seed_scheduled_jobs.sql
