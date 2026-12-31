"""Seed the database with demo data matching the frontend mock data.

Usage: python -m scripts.seed_data
"""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

ORG_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
NOW = datetime.now(timezone.utc)


def _id(n: int) -> uuid.UUID:
    return uuid.UUID(f"00000000-0000-0000-0000-{n:012d}")


SOURCES = [
    {"id": _id(101), "name": "Production PostgreSQL", "source_type": "postgresql", "description": "Main transactional database", "connection_params": {"host": "db-prod.internal", "port": 5432, "database": "prod_main"}},
    {"id": _id(102), "name": "Analytics Snowflake", "source_type": "snowflake", "description": "Analytics data warehouse", "connection_params": {"account": "acme-analytics", "warehouse": "COMPUTE_WH"}},
    {"id": _id(103), "name": "Data Lake S3", "source_type": "s3", "description": "Raw data lake on S3", "connection_params": {"bucket": "acme-datalake", "region": "ap-south-1"}},
    {"id": _id(104), "name": "MongoDB Logs", "source_type": "mongodb", "description": "Application log store", "connection_params": {"host": "mongo.internal", "port": 27017}},
    {"id": _id(105), "name": "Kafka Streams", "source_type": "kafka", "description": "Real-time event streams", "connection_params": {"bootstrap_servers": "kafka.internal:9092"}},
    {"id": _id(106), "name": "BigQuery Analytics", "source_type": "bigquery", "description": "GCP analytics warehouse", "connection_params": {"project": "acme-bq"}},
    {"id": _id(107), "name": "MySQL Legacy", "source_type": "mysql", "description": "Legacy CRM database", "connection_params": {"host": "mysql-legacy.internal", "port": 3306}},
    {"id": _id(108), "name": "SQLite Local", "source_type": "sqlite", "description": "Local development database", "connection_params": {"path": "/data/local.db"}},
    {"id": _id(109), "name": "CSV Uploads", "source_type": "csv", "description": "Uploaded CSV datasets", "connection_params": {"path": "/data/uploads"}},
    {"id": _id(110), "name": "MSSQL Reporting", "source_type": "mssql", "description": "SQL Server reporting DB", "connection_params": {"host": "mssql.internal", "port": 1433}},
]

DOMAINS = ["Finance", "Marketing", "Operations", "HR", "Engineering", "Sales", "Support"]
OWNERS = [
    {"id": _id(201), "email": "sarah.chen@acme.com", "name": "Sarah Chen"},
    {"id": _id(202), "email": "james.lee@acme.com", "name": "James Lee"},
    {"id": _id(203), "email": "emily.davis@acme.com", "name": "Emily Davis"},
    {"id": _id(204), "email": "mike.johnson@acme.com", "name": "Mike Johnson"},
    {"id": _id(205), "email": "priya.sharma@acme.com", "name": "Priya Sharma"},
    {"id": _id(206), "email": "aricia.dubey@acme.com", "name": "Aricia Dubey"},
    {"id": _id(207), "email": "kushal.krishna@acme.com", "name": "Kushal Krishna"},
]

ROLES = [
    {"id": _id(301), "name": "Admin", "description": "Full system access"},
    {"id": _id(302), "name": "Data Steward", "description": "Manage data quality rules and classifications"},
    {"id": _id(303), "name": "Data Engineer", "description": "Configure sources and pipelines"},
    {"id": _id(304), "name": "Analyst", "description": "View dashboards and reports"},
    {"id": _id(305), "name": "Compliance Officer", "description": "Manage compliance and PII classification"},
]

TABLES = [
    ("prod.public.orders", "table", _id(101), "Finance", 2450000, _id(201)),
    ("prod.public.customers", "table", _id(101), "Marketing", 890000, _id(202)),
    ("prod.public.products", "table", _id(101), "Operations", 15200, _id(203)),
    ("prod.public.payments", "table", _id(101), "Finance", 3100000, _id(201)),
    ("prod.public.inventory", "table", _id(101), "Operations", 45000, _id(203)),
    ("prod.public.employees", "table", _id(101), "HR", 2800, _id(204)),
    ("prod.public.departments", "table", _id(101), "HR", 42, _id(204)),
    ("prod.public.suppliers", "table", _id(101), "Operations", 1200, _id(203)),
    ("prod.public.shipments", "table", _id(101), "Operations", 580000, _id(203)),
    ("prod.public.returns", "table", _id(101), "Finance", 125000, _id(201)),
    ("analytics.public.daily_revenue", "view", _id(102), "Finance", 1095, _id(201)),
    ("analytics.public.customer_segments", "view", _id(102), "Marketing", 890000, _id(202)),
    ("analytics.public.product_performance", "view", _id(102), "Sales", 15200, _id(205)),
    ("analytics.public.inventory_forecast", "view", _id(102), "Operations", 45000, _id(203)),
    ("analytics.public.employee_metrics", "view", _id(102), "HR", 2800, _id(204)),
    ("datalake.raw.clickstream", "table", _id(103), "Marketing", 50000000, _id(202)),
    ("datalake.raw.server_logs", "table", _id(103), "Engineering", 120000000, _id(206)),
    ("datalake.raw.iot_telemetry", "table", _id(103), "Engineering", 85000000, _id(206)),
    ("datalake.raw.social_mentions", "table", _id(103), "Marketing", 2500000, _id(202)),
    ("datalake.raw.support_tickets", "table", _id(103), "Support", 450000, _id(205)),
    ("logs.app.events", "table", _id(104), "Engineering", 200000000, _id(206)),
    ("logs.app.errors", "table", _id(104), "Engineering", 15000000, _id(206)),
    ("logs.app.audit", "table", _id(104), "Engineering", 8500000, _id(206)),
    ("streams.events.orders", "table", _id(105), "Finance", None, _id(201)),
    ("streams.events.inventory", "table", _id(105), "Operations", None, _id(203)),
    ("streams.events.user_activity", "table", _id(105), "Marketing", None, _id(202)),
    ("bq.analytics.web_sessions", "table", _id(106), "Marketing", 35000000, _id(202)),
    ("bq.analytics.conversions", "table", _id(106), "Sales", 2800000, _id(205)),
    ("bq.analytics.ad_performance", "table", _id(106), "Marketing", 980000, _id(202)),
    ("bq.analytics.attribution", "view", _id(106), "Marketing", 2800000, _id(202)),
    ("legacy.crm.contacts", "table", _id(107), "Sales", 350000, _id(205)),
    ("legacy.crm.deals", "table", _id(107), "Sales", 125000, _id(205)),
    ("legacy.crm.activities", "table", _id(107), "Sales", 2500000, _id(205)),
    ("local.dev.test_orders", "table", _id(108), "Engineering", 10000, _id(206)),
    ("local.dev.test_customers", "table", _id(108), "Engineering", 5000, _id(206)),
    ("uploads.csv.q4_sales", "table", _id(109), "Finance", 85000, _id(201)),
    ("uploads.csv.hr_survey", "table", _id(109), "HR", 2800, _id(204)),
    ("uploads.csv.vendor_scores", "table", _id(109), "Operations", 1200, _id(203)),
    ("reporting.dbo.financial_summary", "view", _id(110), "Finance", 365, _id(201)),
    ("reporting.dbo.compliance_audit", "view", _id(110), "Finance", 12000, _id(205)),
    ("prod.public.order_items", "table", _id(101), "Finance", 7800000, _id(201)),
    ("prod.public.categories", "table", _id(101), "Operations", 85, _id(203)),
    ("prod.public.reviews", "table", _id(101), "Marketing", 450000, _id(202)),
    ("prod.public.wishlists", "table", _id(101), "Marketing", 125000, _id(202)),
    ("prod.public.coupons", "table", _id(101), "Sales", 3500, _id(205)),
    ("analytics.public.churn_prediction", "view", _id(102), "Marketing", 890000, _id(202)),
    ("analytics.public.ltv_model", "view", _id(102), "Finance", 890000, _id(201)),
    ("datalake.raw.email_events", "table", _id(103), "Marketing", 15000000, _id(202)),
    ("datalake.raw.push_notifications", "table", _id(103), "Marketing", 8500000, _id(202)),
    ("bq.analytics.search_queries", "table", _id(106), "Marketing", 12000000, _id(202)),
]

COLUMNS_FOR_ORDERS = [
    ("order_id", "bigint", 1, False, True),
    ("customer_id", "bigint", 2, False, False),
    ("order_date", "timestamp", 3, False, False),
    ("total_amount", "numeric(12,2)", 4, False, False),
    ("currency", "varchar(3)", 5, False, False),
    ("status", "varchar(20)", 6, False, False),
    ("shipping_address", "text", 7, True, False),
    ("billing_address", "text", 8, True, False),
    ("payment_method", "varchar(30)", 9, False, False),
    ("discount_amount", "numeric(10,2)", 10, True, False),
    ("tax_amount", "numeric(10,2)", 11, False, False),
    ("created_at", "timestamp", 12, False, False),
    ("updated_at", "timestamp", 13, False, False),
    ("shipped_at", "timestamp", 14, True, False),
    ("delivered_at", "timestamp", 15, True, False),
    ("cancelled_at", "timestamp", 16, True, False),
    ("notes", "text", 17, True, False),
    ("channel", "varchar(20)", 18, False, False),
]

COLUMNS_FOR_CUSTOMERS = [
    ("customer_id", "bigint", 1, False, True),
    ("email", "varchar(320)", 2, False, False),
    ("first_name", "varchar(100)", 3, False, False),
    ("last_name", "varchar(100)", 4, False, False),
    ("phone", "varchar(20)", 5, True, False),
    ("date_of_birth", "date", 6, True, False),
    ("address_line1", "text", 7, True, False),
    ("city", "varchar(100)", 8, True, False),
    ("country", "varchar(2)", 9, False, False),
    ("created_at", "timestamp", 10, False, False),
]

RULE_TYPES = ["not_null", "unique", "range", "pattern", "freshness", "custom_sql", "referential", "cardinality", "distribution", "schema"]

RULES = [
    ("Not Null: customer_id", "not_null", "critical", 0, {"column": "customer_id"}),
    ("Unique: order_id", "unique", "critical", 0, {"column": "order_id"}),
    ("Range: total_amount > 0", "range", "high", 0, {"column": "total_amount", "min": 0}),
    ("Not Null: email", "not_null", "high", 1, {"column": "email"}),
    ("Pattern: email format", "pattern", "medium", 1, {"column": "email", "regex": "^[^@]+@[^@]+\\.[^@]+$"}),
    ("Freshness: orders < 24h", "freshness", "high", 0, {"max_age_hours": 24}),
    ("Unique: customer_id", "unique", "critical", 1, {"column": "customer_id"}),
    ("Range: quantity 1-10000", "range", "medium", 2, {"column": "quantity", "min": 1, "max": 10000}),
    ("Not Null: payment_method", "not_null", "high", 3, {"column": "payment_method"}),
    ("Referential: customer exists", "referential", "critical", 0, {"column": "customer_id", "reference_table": "customers"}),
    ("Distribution: amount stddev < 3", "distribution", "medium", 3, {"column": "amount", "max_stddev": 3}),
    ("Schema: no column removals", "schema", "critical", 0, {}),
    ("Not Null: status", "not_null", "high", 0, {"column": "status"}),
    ("Cardinality: status in 5", "cardinality", "medium", 0, {"column": "status", "max_distinct": 5}),
    ("Custom SQL: revenue > 0", "custom_sql", "medium", 10, {"sql": "SELECT COUNT(*) FROM orders WHERE total_amount <= 0"}),
]

ANOMALIES = [
    ("Null Rate Anomaly", "null_rate", "critical", 0, 0.8, 23.4, 4.2, "customer_id null rate spiked from 0.8% to 23.4%"),
    ("Distribution Shift", "mean", "high", 1, 45.2, 12.8, 3.1, "Mean value dropped significantly indicating distribution shift"),
    ("Volume Anomaly", "row_count", "medium", 2, 15000, 8500, 2.5, "Row count dropped below expected threshold"),
    ("Freshness Violation", "freshness_hours", "high", 0, 24.0, 72.0, 2.0, "Data not updated for 72 hours, expected within 24"),
    ("Schema Drift", "column_count", "critical", 3, 18, 15, 0.0, "Three columns removed from schema"),
]


async def seed(db_url: str) -> None:
    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        async with session.begin():
            existing = await session.execute(text("SELECT COUNT(*) FROM organization"))
            if existing.scalar() > 0:
                print("Database already seeded. Skipping.")
                return

            # Organization
            await session.execute(text("""
                INSERT INTO organization (id, name, slug, settings) VALUES
                (:id, :name, :slug, :settings)
            """), {"id": str(ORG_ID), "name": "DataTrust Demo", "slug": "datatrust-demo", "settings": "{}"})

            # Roles
            for r in ROLES:
                await session.execute(text("""
                    INSERT INTO role (id, org_id, name, description, is_system) VALUES
                    (:id, :org_id, :name, :desc, true)
                """), {"id": str(r["id"]), "org_id": str(ORG_ID), "name": r["name"], "desc": r["description"]})

            # Users
            role_assignments = [0, 1, 2, 3, 4, 1, 0]
            for i, u in enumerate(OWNERS):
                await session.execute(text("""
                    INSERT INTO "user" (id, org_id, email, display_name, is_active) VALUES
                    (:id, :org_id, :email, :name, true)
                """), {"id": str(u["id"]), "org_id": str(ORG_ID), "email": u["email"], "name": u["name"]})

                await session.execute(text("""
                    INSERT INTO user_role (user_id, role_id) VALUES (:uid, :rid)
                """), {"uid": str(u["id"]), "rid": str(ROLES[role_assignments[i]]["id"])})

            # Sources
            for s in SOURCES:
                import json
                await session.execute(text("""
                    INSERT INTO source (id, org_id, name, description, source_type, connection_params, status) VALUES
                    (:id, :org_id, :name, :desc, :stype, :params, 'active')
                """), {
                    "id": str(s["id"]), "org_id": str(ORG_ID),
                    "name": s["name"], "desc": s["description"],
                    "stype": s["source_type"], "params": json.dumps(s["connection_params"]),
                })

            # Assets (50 tables/views)
            asset_ids = []
            for idx, (fqn, atype, source_id, domain, rows, owner_id) in enumerate(TABLES):
                aid = _id(1000 + idx)
                asset_ids.append(aid)
                name = fqn.split(".")[-1]
                score = round(70 + (idx * 0.6) % 25, 1) if idx < 45 else round(55 + (idx * 1.3) % 20, 1)
                await session.execute(text("""
                    INSERT INTO asset (id, source_id, name, fully_qualified_name, asset_type, domain, row_count, owner_id, quality_score, freshness_status) VALUES
                    (:id, :sid, :name, :fqn, :atype, :domain, :rows, :owner, :score, :freshness)
                """), {
                    "id": str(aid), "sid": str(source_id),
                    "name": name, "fqn": fqn, "atype": atype,
                    "domain": domain, "rows": rows, "owner": str(owner_id),
                    "score": score, "freshness": "fresh" if idx % 3 != 0 else "stale",
                })

            # Columns for first two assets (orders, customers)
            for col_idx, (cname, ctype, pos, nullable, pk) in enumerate(COLUMNS_FOR_ORDERS):
                await session.execute(text("""
                    INSERT INTO "column" (id, asset_id, name, data_type, ordinal_position, is_nullable, is_primary_key) VALUES
                    (:id, :aid, :name, :dtype, :pos, :nullable, :pk)
                """), {
                    "id": str(_id(5000 + col_idx)), "aid": str(asset_ids[0]),
                    "name": cname, "dtype": ctype, "pos": pos,
                    "nullable": nullable, "pk": pk,
                })

            for col_idx, (cname, ctype, pos, nullable, pk) in enumerate(COLUMNS_FOR_CUSTOMERS):
                await session.execute(text("""
                    INSERT INTO "column" (id, asset_id, name, data_type, ordinal_position, is_nullable, is_primary_key) VALUES
                    (:id, :aid, :name, :dtype, :pos, :nullable, :pk)
                """), {
                    "id": str(_id(5100 + col_idx)), "aid": str(asset_ids[1]),
                    "name": cname, "dtype": ctype, "pos": pos,
                    "nullable": nullable, "pk": pk,
                })

            # Rules
            for r_idx, (rname, rtype, severity, asset_offset, params) in enumerate(RULES):
                import json
                await session.execute(text("""
                    INSERT INTO rule (id, org_id, name, rule_type, severity, asset_id, parameters, enabled) VALUES
                    (:id, :org_id, :name, :rtype, :severity, :aid, :params, true)
                """), {
                    "id": str(_id(3000 + r_idx)), "org_id": str(ORG_ID),
                    "name": rname, "rtype": rtype, "severity": severity,
                    "aid": str(asset_ids[asset_offset]),
                    "params": json.dumps(params),
                })

            # Anomalies
            for a_idx, (aname, metric, severity, asset_offset, expected, actual, sigma, desc) in enumerate(ANOMALIES):
                await session.execute(text("""
                    INSERT INTO anomaly (id, org_id, asset_id, metric_name, severity, status, expected_value, actual_value, deviation_sigma, description, detected_at) VALUES
                    (:id, :org_id, :aid, :metric, :severity, 'open', :expected, :actual, :sigma, :desc, :detected)
                """), {
                    "id": str(_id(4000 + a_idx)), "org_id": str(ORG_ID),
                    "aid": str(asset_ids[asset_offset]), "metric": metric,
                    "severity": severity, "expected": expected,
                    "actual": actual, "sigma": sigma, "desc": desc,
                    "detected": NOW - timedelta(hours=a_idx * 6),
                })

            # Incidents
            incidents = [
                ("Null Rate Spike in Orders", "critical", "open", _id(202), "customer_id null rate spiked to 23.4%"),
                ("SLO Breach: Revenue Pipeline", "high", "investigating", _id(202), "Revenue pipeline exceeded 24h SLO"),
                ("Schema Drift: Products Table", "critical", "investigating", _id(206), "Three columns removed from products schema"),
                ("Volume Drop: Clickstream", "medium", "open", _id(202), "Clickstream volume dropped 43% below baseline"),
                ("Freshness: HR Survey Data", "low", "resolved", _id(204), "HR survey data not refreshed for 72 hours"),
            ]
            for i_idx, (title, severity, status, assignee, desc) in enumerate(incidents):
                await session.execute(text("""
                    INSERT INTO incident (id, org_id, title, severity, status, assigned_to, description, created_at) VALUES
                    (:id, :org_id, :title, :severity, :status, :assignee, :desc, :created)
                """), {
                    "id": str(_id(6000 + i_idx)), "org_id": str(ORG_ID),
                    "title": title, "severity": severity, "status": status,
                    "assignee": str(assignee), "desc": desc,
                    "created": NOW - timedelta(days=i_idx),
                })

            # Alert channels
            channels = [
                ("Slack #data-alerts", "slack", {"webhook_url": "https://hooks.slack.com/services/xxx"}),
                ("PagerDuty On-Call", "pagerduty", {"routing_key": "xxx"}),
                ("Email — Data Team", "email", {"to": ["data-team@acme.com"]}),
            ]
            for ch_idx, (name, ch_type, config) in enumerate(channels):
                import json
                await session.execute(text("""
                    INSERT INTO alert_channel (id, org_id, name, channel_type, configuration, enabled) VALUES
                    (:id, :org_id, :name, :ctype, :config, true)
                """), {
                    "id": str(_id(7000 + ch_idx)), "org_id": str(ORG_ID),
                    "name": name, "ctype": ch_type, "config": json.dumps(config),
                })

        print(f"Seeded: 1 org, {len(OWNERS)} users, {len(ROLES)} roles, "
              f"{len(SOURCES)} sources, {len(TABLES)} assets, "
              f"{len(RULES)} rules, {len(ANOMALIES)} anomalies, "
              f"{len(incidents)} incidents, {len(channels)} alert channels")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed(settings.DATABASE_URL))
