-- Init script: runs on first container start
-- Loads full schema, indexes, views, and functions

\i /docker-entrypoint-initdb.d/schema/001_tables.sql
\i /docker-entrypoint-initdb.d/schema/002_indexes.sql
\i /docker-entrypoint-initdb.d/schema/003_views.sql
\i /docker-entrypoint-initdb.d/schema/004_functions.sql
