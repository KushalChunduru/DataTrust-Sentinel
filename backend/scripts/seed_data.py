"""Seed the database with demo data matching the frontend mock data.

Usage: python -m scripts.seed_data
"""

import asyncio
import hashlib
import json
import math
import os
import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.auth import hash_password
from app.config import settings
from app.services.metrics_store import DEFINITIONS

ORG_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
NOW = datetime.now(UTC)


def _id(n: int) -> uuid.UUID:
    return uuid.UUID(f"00000000-0000-0000-0000-{n:012d}")


SOURCES = [
    {
        "id": _id(101),
        "name": "Production PostgreSQL",
        "source_type": "postgresql",
        "description": "Main transactional database",
        "connection_params": {"host": "db-prod.internal", "port": 5432, "database": "prod_main"},
    },
    {
        "id": _id(102),
        "name": "Analytics Snowflake",
        "source_type": "snowflake",
        "description": "Analytics data warehouse",
        "connection_params": {"account": "acme-analytics", "warehouse": "COMPUTE_WH"},
    },
    {
        "id": _id(103),
        "name": "Data Lake S3",
        "source_type": "s3",
        "description": "Raw data lake on S3",
        "connection_params": {"bucket": "acme-datalake", "region": "ap-south-1"},
    },
    {
        "id": _id(104),
        "name": "MongoDB Logs",
        "source_type": "mongodb",
        "description": "Application log store",
        "connection_params": {"host": "mongo.internal", "port": 27017},
    },
    {
        "id": _id(105),
        "name": "Kafka Streams",
        "source_type": "kafka",
        "description": "Real-time event streams",
        "connection_params": {"bootstrap_servers": "kafka.internal:9092"},
    },
    {
        "id": _id(106),
        "name": "BigQuery Analytics",
        "source_type": "bigquery",
        "description": "GCP analytics warehouse",
        "connection_params": {"project": "acme-bq"},
    },
    {
        "id": _id(107),
        "name": "MySQL Legacy",
        "source_type": "mysql",
        "description": "Legacy CRM database",
        "connection_params": {"host": "mysql-legacy.internal", "port": 3306},
    },
    {
        "id": _id(108),
        "name": "SQLite Local",
        "source_type": "sqlite",
        "description": "Local development database",
        "connection_params": {"path": "/data/local.db"},
    },
    {
        "id": _id(109),
        "name": "CSV Uploads",
        "source_type": "csv",
        "description": "Uploaded CSV datasets",
        "connection_params": {"path": "/data/uploads"},
    },
    {
        "id": _id(110),
        "name": "MSSQL Reporting",
        "source_type": "mssql",
        "description": "SQL Server reporting DB",
        "connection_params": {"host": "mssql.internal", "port": 1433},
    },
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

ROLES = ["admin", "steward", "engineer", "analyst", "viewer"]  # also created by the auth migration
# One role per entry of OWNERS
ROLE_ASSIGNMENTS = ["admin", "steward", "engineer", "analyst", "viewer", "engineer", "admin"]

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
    ("datalake.staging.etl_customers", "table", _id(103), "Engineering", 85000000, _id(206)),
    ("datalake.staging.etl_events", "table", _id(103), "Marketing", 2500000, _id(202)),
    ("datalake.raw.support_tickets", "table", _id(103), "Support", 450000, _id(205)),
    ("logs.app.events", "table", _id(104), "Engineering", 200000000, _id(206)),
    ("logs.app.errors", "table", _id(104), "Engineering", 15000000, _id(206)),
    ("warehouse.staging.stg_orders", "table", _id(104), "Engineering", 8500000, _id(206)),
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
    ("warehouse.core.fact_orders", "table", _id(108), "Engineering", 10000, _id(206)),
    ("warehouse.core.dim_customers", "table", _id(108), "Engineering", 5000, _id(206)),
    ("uploads.csv.q4_sales", "table", _id(109), "Finance", 85000, _id(201)),
    ("uploads.csv.hr_survey", "table", _id(109), "HR", 2800, _id(204)),
    ("uploads.csv.vendor_scores", "table", _id(109), "Operations", 1200, _id(203)),
    ("reporting.dbo.financial_summary", "view", _id(110), "Finance", 365, _id(201)),
    ("reporting.dbo.Executive Dashboard", "view", _id(110), "Finance", 12000, _id(205)),
    ("prod.public.order_items", "table", _id(101), "Finance", 7800000, _id(201)),
    ("prod.public.training_records", "table", _id(101), "HR", 85, _id(203)),
    ("prod.public.payroll", "table", _id(101), "HR", 450000, _id(202)),
    ("prod.public.attendance", "table", _id(101), "HR", 125000, _id(202)),
    ("prod.public.recruitment", "table", _id(101), "HR", 3500, _id(205)),
    ("analytics.public.churn_prediction", "view", _id(102), "Marketing", 890000, _id(202)),
    ("analytics.public.ltv_model", "view", _id(102), "Finance", 890000, _id(201)),
    ("warehouse.ml.ml_features", "table", _id(103), "Marketing", 15000000, _id(202)),
    ("warehouse.marts.orders_daily", "table", _id(103), "Marketing", 8500000, _id(202)),
    ("warehouse.ml.fraud_scores", "table", _id(106), "Marketing", 12000000, _id(202)),
]

CRITICAL_ASSETS = {
    "orders",
    "payments",
    "customers",
    "fact_orders",
    "dim_customers",
    "fraud_scores",
    "Executive Dashboard",
}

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

RULE_TYPES = [
    "not_null",
    "unique",
    "range",
    "pattern",
    "freshness",
    "custom_sql",
    "referential",
    "cardinality",
    "distribution",
    "schema",
]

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
    (
        "Referential: customer exists",
        "referential",
        "critical",
        0,
        {"column": "customer_id", "reference_table": "customers"},
    ),
    ("Distribution: amount stddev < 3", "distribution", "medium", 3, {"column": "amount", "max_stddev": 3}),
    ("Schema: no column removals", "schema", "critical", 0, {}),
    ("Not Null: status", "not_null", "high", 0, {"column": "status"}),
    ("Cardinality: status in 5", "cardinality", "medium", 0, {"column": "status", "max_distinct": 5}),
    (
        "Custom SQL: revenue > 0",
        "custom_sql",
        "medium",
        10,
        {"sql": "SELECT COUNT(*) FROM orders WHERE total_amount <= 0"},
    ),
]

DOMAIN_ASSETS = {
    "Finance": [
        ".orders",
        ".payments",
        ".returns",
        ".daily_revenue",
        ".fact_orders",
        ".financial_summary",
        ".Executive Dashboard",
        ".ltv_model",
        ".q4_sales",
        "events.orders",
    ],
    "Customer": [
        ".customers",
        ".customer_segments",
        ".churn_prediction",
        ".dim_customers",
        ".etl_customers",
        ".contacts",
        ".support_tickets",
        ".user_activity",
        ".web_sessions",
        ".clickstream",
    ],
    "Analytics": [
        ".orders_daily",
        ".fraud_scores",
        ".ml_features",
        ".daily_revenue",
        ".product_performance",
        ".inventory_forecast",
        ".conversions",
        ".ad_performance",
        ".attribution",
        ".etl_events",
    ],
    "HR": [
        ".employees",
        ".departments",
        ".employee_metrics",
        ".hr_survey",
        ".payroll",
        ".attendance",
        ".recruitment",
        ".training_records",
    ],
    "Operations": [
        ".products",
        "public.inventory",
        ".suppliers",
        ".shipments",
        ".inventory_forecast",
        "events.inventory",
        ".vendor_scores",
        ".stg_orders",
        "app.events",
        ".errors",
    ],
}

# (asset index, change, column, previous, current, severity)
SCHEMA_CHANGES = [
    (0, "addition", "channel", None, "varchar(20)", "non_breaking"),
    (1, "type_change", "date_of_birth", "varchar(10)", "date", "breaking"),
    (2, "removal", "legacy_sku", "varchar(40)", None, "breaking"),
    (2, "addition", "brand", None, "varchar(80)", "non_breaking"),
    (3, "addition", "gateway_reference", None, "varchar(64)", "non_breaking"),
]

# Assets with 90 days of history; the first five also carry drift scores, two of them significant.
KEY_ASSETS = [
    "orders",
    "payments",
    "customers",
    "fact_orders",
    "dim_customers",
    "orders_daily",
    "fraud_scores",
    "ml_features",
    "products",
    "clickstream",
]
DRIFT_SCORES = {
    "orders": (0.04, 0.05),
    "payments": (0.31, 0.22),
    "customers": (0.06, 0.07),
    "fact_orders": (0.27, 0.19),
    "dim_customers": (0.03, 0.04),
}
# metric -> (days ago, factor) for the injected anomalies
INJECTED = {"null_rate": (2, 12.0), "row_count": (5, 0.45), "mean": (9, 1.6), "freshness_hours": (1, 9.0)}

LINEAGE = [
    ("orders", "stg_orders", "transform", "stage_orders"),
    ("customers", "etl_customers", "transform", "clean_customers"),
    ("events", "etl_events", "transform", "parse_events"),
    ("stg_orders", "fact_orders", "transform", "build_fact_orders"),
    ("payments", "fact_orders", "transform", "build_fact_orders"),
    ("etl_customers", "dim_customers", "transform", "build_dim_customers"),
    ("etl_events", "ml_features", "transform", "build_features"),
    ("dim_customers", "ml_features", "transform", "build_features"),
    ("ml_features", "fraud_scores", "ml_input", "score_fraud"),
    ("fact_orders", "fraud_scores", "ml_input", "score_fraud"),
    ("fact_orders", "orders_daily", "transform", "aggregate_orders"),
    ("orders_daily", "daily_revenue", "transform", "revenue_rollup"),
    ("dim_customers", "customer_segments", "transform", "segment_customers"),
    ("customer_segments", "churn_prediction", "ml_input", "train_churn"),
    ("clickstream", "web_sessions", "transform", "sessionise"),
    ("daily_revenue", "Executive Dashboard", "report", "publish_dashboard"),
    ("fraud_scores", "Executive Dashboard", "report", "publish_dashboard"),
    ("churn_prediction", "Executive Dashboard", "report", "publish_dashboard"),
]

ANOMALIES = [
    (
        "Null Rate Anomaly",
        "null_rate",
        "critical",
        0,
        0.8,
        23.4,
        4.2,
        "customer_id null rate spiked from 0.8% to 23.4%",
    ),
    (
        "Distribution Shift",
        "mean",
        "high",
        1,
        45.2,
        12.8,
        3.1,
        "Mean value dropped significantly indicating distribution shift",
    ),
    ("Volume Anomaly", "row_count", "medium", 2, 15000, 8500, 2.5, "Row count dropped below expected threshold"),
    (
        "Freshness Violation",
        "freshness_hours",
        "high",
        0,
        24.0,
        72.0,
        2.0,
        "Data not updated for 72 hours, expected within 24",
    ),
    ("Schema Drift", "column_count", "critical", 3, 18, 15, 0.0, "Three columns removed from schema"),
]


async def _seed_metrics(session: AsyncSession, asset_ids: list[uuid.UUID]) -> int:
    """90 days of seasonal metrics for the key assets and 30 days of trust scores for every asset."""
    definitions = {name: uuid.uuid5(ORG_ID, name) for name in DEFINITIONS}
    for name, (display, unit, pillar) in DEFINITIONS.items():
        await session.execute(
            text("""
            INSERT INTO metric_definition (id, name, display_name, unit, pillar, level, exact_or_approx)
            VALUES (:id, :name, :display, :unit, :pillar, 'table', 'exact') ON CONFLICT (name) DO NOTHING
        """),
            {"id": str(definitions[name]), "name": name, "display": display, "unit": unit, "pillar": pillar},
        )
    found = await session.execute(text("SELECT name, id FROM metric_definition"))
    definitions = {name: def_id for name, def_id in found.all()}

    rng = random.Random(42)  # repeatable demo data
    points: list[dict] = []

    def add(asset_id: uuid.UUID, metric: str, days_ago: int, value: float) -> None:
        points.append(
            {
                "id": str(uuid.uuid4()),
                "aid": str(asset_id),
                "mdef": str(definitions[metric]),
                "value": float(value),
                "at": NOW - timedelta(days=days_ago),
            }
        )

    for index, table in enumerate(TABLES):
        asset_id, name = asset_ids[index], table[0].split(".")[-1]
        score = (
            await session.execute(text("SELECT quality_score FROM asset WHERE id = :id"), {"id": str(asset_id)})
        ).scalar() * 100
        for days_ago in range(30):
            wobble = rng.uniform(-1.5, 1.5) if days_ago else 0
            add(asset_id, "trust_score", days_ago, round(min(100.0, max(0.0, score + wobble)), 2))

        if name not in KEY_ASSETS:
            continue
        rows = table[4] or 100000
        for days_ago in range(90):
            weekly = math.sin((90 - days_ago) * 2 * math.pi / 7)  # weekday/weekend cycle
            values = {
                "row_count": rows * (1 - days_ago * 0.001) * (1 + 0.04 * weekly + rng.gauss(0, 0.005)),
                "null_rate": max(0.0, 1.0 + 0.2 * weekly + rng.gauss(0, 0.05)),
                "mean": 100 * (1 + 0.03 * weekly + rng.gauss(0, 0.01)),
                "freshness_hours": max(0.1, 4 + 0.5 * weekly + rng.gauss(0, 0.3)),
            }
            for metric, value in values.items():
                spike_day, factor = INJECTED[metric]
                add(asset_id, metric, days_ago, round(value * (factor if days_ago == spike_day else 1), 3))
        if name in DRIFT_SCORES:
            psi, ks = DRIFT_SCORES[name]
            for days_ago in range(7):
                add(asset_id, "drift_psi", days_ago, round(psi if days_ago < 2 else 0.03, 3))
                add(asset_id, "drift_ks", days_ago, round(ks if days_ago < 2 else 0.04, 3))

    await session.execute(
        text("""
        INSERT INTO metric_value (id, asset_id, metric_def_id, value, measured_at)
        VALUES (:id, :aid, :mdef, :value, :at)
    """),
        points,
    )
    return len(points)


async def seed(db_url: str) -> None:
    engine = create_async_engine(db_url, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        async with session.begin():
            existing = await session.execute(text("SELECT COUNT(*) FROM source"))
            if existing.scalar() > 0:
                print("Database already seeded. Skipping.")
                return

            # Organization
            await session.execute(
                text("""
                INSERT INTO organization (id, name, slug, settings) VALUES
                (:id, :name, :slug, :settings)
                ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, slug = EXCLUDED.slug
            """),
                {"id": str(ORG_ID), "name": "DataTrust Demo", "slug": "datatrust-demo", "settings": "{}"},
            )

            # Roles
            for name in ROLES:
                await session.execute(
                    text("""
                    INSERT INTO role (id, org_id, name, is_system) VALUES (:id, :org_id, :name, true)
                    ON CONFLICT (org_id, name) DO NOTHING
                """),
                    {"id": str(uuid.uuid4()), "org_id": str(ORG_ID), "name": name},
                )

            # Users. They can sign in only when a password is supplied through the environment.
            password = os.environ.get("DTS_SEED_PASSWORD")
            password_hash = hash_password(password) if password else None
            for u, role in zip(OWNERS, ROLE_ASSIGNMENTS, strict=False):
                await session.execute(
                    text("""
                    INSERT INTO "user" (id, org_id, email, display_name, is_active, password_hash) VALUES
                    (:id, :org_id, :email, :name, true, :password_hash)
                    ON CONFLICT DO NOTHING
                """),
                    {
                        "id": str(u["id"]),
                        "org_id": str(ORG_ID),
                        "email": u["email"],
                        "name": u["name"],
                        "password_hash": password_hash,
                    },
                )
                await session.execute(
                    text("""
                    INSERT INTO user_role (user_id, role_id)
                    SELECT :uid, id FROM role WHERE org_id = :org_id AND name = :role
                    ON CONFLICT DO NOTHING
                """),
                    {"uid": str(u["id"]), "org_id": str(ORG_ID), "role": role},
                )

            # Sources
            for s in SOURCES:
                await session.execute(
                    text("""
                    INSERT INTO source (id, org_id, name, description, source_type, connection_params, status) VALUES
                    (:id, :org_id, :name, :desc, :stype, :params, 'active')
                """),
                    {
                        "id": str(s["id"]),
                        "org_id": str(ORG_ID),
                        "name": s["name"],
                        "desc": s["description"],
                        "stype": s["source_type"],
                        "params": json.dumps(s["connection_params"]),
                    },
                )

            # Assets (50 tables/views)
            asset_ids = []
            for idx, (fqn, atype, source_id, domain, rows, owner_id) in enumerate(TABLES):
                aid = _id(1000 + idx)
                asset_ids.append(aid)
                name = fqn.split(".")[-1]
                score = 70 + (idx * 0.6) % 25 if idx < 45 else 55 + (idx * 1.3) % 20
                score = round(score / 100, 3)  # stored as a 0-1 fraction
                await session.execute(
                    text("""
                    INSERT INTO asset (id, source_id, name, fully_qualified_name, asset_type, domain, row_count, owner_id, quality_score, freshness_status, criticality) VALUES
                    (:id, :sid, :name, :fqn, :atype, :domain, :rows, :owner, :score, :freshness, :criticality)
                """),
                    {
                        "id": str(aid),
                        "sid": str(source_id),
                        "name": name,
                        "fqn": fqn,
                        "atype": atype,
                        "domain": domain,
                        "rows": rows,
                        "owner": str(owner_id),
                        "score": score,
                        "freshness": "fresh" if idx % 3 != 0 else "stale",
                        "criticality": 4 if name in CRITICAL_ASSETS else 3 if domain in ("Finance", "Marketing") else 2,
                    },
                )

            # Columns for first two assets (orders, customers)
            for col_idx, (cname, ctype, pos, nullable, pk) in enumerate(COLUMNS_FOR_ORDERS):
                await session.execute(
                    text("""
                    INSERT INTO "column" (id, asset_id, name, data_type, ordinal_position, is_nullable, is_primary_key) VALUES
                    (:id, :aid, :name, :dtype, :pos, :nullable, :pk)
                """),
                    {
                        "id": str(_id(5000 + col_idx)),
                        "aid": str(asset_ids[0]),
                        "name": cname,
                        "dtype": ctype,
                        "pos": pos,
                        "nullable": nullable,
                        "pk": pk,
                    },
                )

            for col_idx, (cname, ctype, pos, nullable, pk) in enumerate(COLUMNS_FOR_CUSTOMERS):
                await session.execute(
                    text("""
                    INSERT INTO "column" (id, asset_id, name, data_type, ordinal_position, is_nullable, is_primary_key) VALUES
                    (:id, :aid, :name, :dtype, :pos, :nullable, :pk)
                """),
                    {
                        "id": str(_id(5100 + col_idx)),
                        "aid": str(asset_ids[1]),
                        "name": cname,
                        "dtype": ctype,
                        "pos": pos,
                        "nullable": nullable,
                        "pk": pk,
                    },
                )

            # Rules
            for r_idx, (rname, rtype, severity, asset_offset, params) in enumerate(RULES):
                await session.execute(
                    text("""
                    INSERT INTO rule (id, org_id, name, rule_type, severity, asset_id, parameters, enabled) VALUES
                    (:id, :org_id, :name, :rtype, :severity, :aid, :params, true)
                """),
                    {
                        "id": str(_id(3000 + r_idx)),
                        "org_id": str(ORG_ID),
                        "name": rname,
                        "rtype": rtype,
                        "severity": severity,
                        "aid": str(asset_ids[asset_offset]),
                        "params": json.dumps(params),
                    },
                )

            # Anomalies
            for a_idx, (_aname, metric, severity, asset_offset, expected, actual, sigma, desc) in enumerate(ANOMALIES):
                await session.execute(
                    text("""
                    INSERT INTO anomaly (id, org_id, asset_id, metric_name, severity, status, expected_value, actual_value, deviation_sigma, description, detected_at) VALUES
                    (:id, :org_id, :aid, :metric, :severity, 'open', :expected, :actual, :sigma, :desc, :detected)
                """),
                    {
                        "id": str(_id(4000 + a_idx)),
                        "org_id": str(ORG_ID),
                        "aid": str(asset_ids[asset_offset]),
                        "metric": metric,
                        "severity": severity,
                        "expected": expected,
                        "actual": actual,
                        "sigma": sigma,
                        "desc": desc,
                        "detected": NOW - timedelta(hours=a_idx * 6),
                    },
                )

            # Incidents
            incidents = [
                ("Null Rate Spike in Orders", "critical", "open", _id(202), "customer_id null rate spiked to 23.4%"),
                (
                    "SLO Breach: Revenue Pipeline",
                    "high",
                    "investigating",
                    _id(202),
                    "Revenue pipeline exceeded 24h SLO",
                ),
                (
                    "Schema Drift: Products Table",
                    "critical",
                    "investigating",
                    _id(206),
                    "Three columns removed from products schema",
                ),
                (
                    "Volume Drop: Clickstream",
                    "medium",
                    "open",
                    _id(202),
                    "Clickstream volume dropped 43% below baseline",
                ),
                ("Freshness: HR Survey Data", "low", "resolved", _id(204), "HR survey data not refreshed for 72 hours"),
            ]
            for i_idx, (title, severity, status, assignee, desc) in enumerate(incidents):
                await session.execute(
                    text("""
                    INSERT INTO incident (id, org_id, title, severity, status, assigned_to, description, created_at) VALUES
                    (:id, :org_id, :title, :severity, :status, :assignee, :desc, :created)
                """),
                    {
                        "id": str(_id(6000 + i_idx)),
                        "org_id": str(ORG_ID),
                        "title": title,
                        "severity": severity,
                        "status": status,
                        "assignee": str(assignee),
                        "desc": desc,
                        "created": NOW - timedelta(days=i_idx),
                    },
                )

            # Sensitivity Labels
            SENSITIVITY_LABELS = [
                {"id": _id(8001), "name": "Public", "category": "Public", "regulation": None},
                {"id": _id(8002), "name": "Internal", "category": "Internal", "regulation": "GDPR"},
                {
                    "id": _id(8003),
                    "name": "Confidential",
                    "category": "Confidential",
                    "regulation": "GDPR,DPDP Act 2023",
                },
                {
                    "id": _id(8004),
                    "name": "Restricted",
                    "category": "Restricted",
                    "regulation": "GDPR,DPDP Act 2023,HIPAA,PCI DSS",
                },
            ]
            for sl in SENSITIVITY_LABELS:
                await session.execute(
                    text("""
                    INSERT INTO sensitivity_label (id, org_id, name, category, regulation) VALUES
                    (:id, :org_id, :name, :category, :regulation)
                """),
                    {
                        "id": str(sl["id"]),
                        "org_id": str(ORG_ID),
                        "name": sl["name"],
                        "category": sl["category"],
                        "regulation": sl["regulation"],
                    },
                )

            # Job for classification results
            classification_job_id = _id(9001)
            await session.execute(
                text("""
                INSERT INTO job (id, org_id, job_type, status) VALUES (:id, :org_id, 'classification_scan', 'completed')
            """),
                {"id": str(classification_job_id), "org_id": str(ORG_ID)},
            )

            # Columns on other assets that hold sensitive data
            EXTRA_COLUMNS = [
                (3, "card_number", "varchar(19)"),
                (3, "billing_email", "varchar(320)"),
                (5, "ssn", "varchar(11)"),
                (5, "salary", "numeric(12,2)"),
                (30, "contact_email", "varchar(320)"),
                (30, "mobile_phone", "varchar(20)"),
            ]
            for col_idx, (asset_idx, cname, ctype) in enumerate(EXTRA_COLUMNS):
                await session.execute(
                    text("""
                    INSERT INTO "column" (id, asset_id, name, data_type, ordinal_position, is_nullable, is_primary_key)
                    VALUES (:id, :aid, :name, :dtype, :pos, true, false)
                """),
                    {
                        "id": str(_id(5200 + col_idx)),
                        "aid": str(asset_ids[asset_idx]),
                        "name": cname,
                        "dtype": ctype,
                        "pos": col_idx + 1,
                    },
                )

            # Classification results: (asset index, column id, label id, confidence, detected type)
            CLASSIFICATIONS = [
                (1, 5101, 8003, 0.97, "email"),
                (1, 5102, 8002, 0.91, "name"),
                (1, 5103, 8002, 0.91, "name"),
                (1, 5104, 8003, 0.95, "phone"),
                (1, 5105, 8003, 0.93, "dob"),
                (1, 5106, 8003, 0.88, "address"),
                (0, 5006, 8003, 0.86, "address"),
                (0, 5007, 8003, 0.86, "address"),
                (0, 5008, 8004, 0.76, "card_number"),
                (3, 5200, 8004, 0.99, "card_number"),
                (3, 5201, 8003, 0.92, "email"),
                (5, 5202, 8004, 0.96, "ssn"),
                (5, 5203, 8004, 0.84, "financial"),
                (30, 5204, 8003, 0.90, "email"),
                (30, 5205, 8003, 0.89, "phone"),
            ]
            label_names = {int(str(sl["id"])[-12:]): sl["name"] for sl in SENSITIVITY_LABELS}
            for cls_idx, (asset_idx, column_no, label_no, confidence, dtype) in enumerate(CLASSIFICATIONS):
                await session.execute(
                    text("""
                    INSERT INTO classification (id, asset_id, column_id, job_id, label_id, confidence, engine) VALUES
                    (:id, :aid, :col_id, :job_id, :label_id, :confidence, :engine)
                """),
                    {
                        "id": str(_id(8200 + cls_idx)),
                        "aid": str(asset_ids[asset_idx]),
                        "col_id": str(_id(column_no)),
                        "job_id": str(classification_job_id),
                        "label_id": str(_id(label_no)),
                        "confidence": confidence,
                        "engine": f"name:{dtype}",
                    },
                )
                await session.execute(
                    text('UPDATE "column" SET sensitivity_label = :label WHERE id = :id'),
                    {"label": label_names[label_no], "id": str(_id(column_no))},
                )

            # Lineage: sources -> staging -> core tables -> features and models -> dashboard
            by_name: dict[str, uuid.UUID] = {}
            for i, table in enumerate(TABLES):
                by_name.setdefault(table[0].split(".")[-1], asset_ids[i])  # prod before streams
            for e_idx, (source, target, etype, job) in enumerate(LINEAGE):
                await session.execute(
                    text("""
                    INSERT INTO lineage_edge (id, source_asset_id, target_asset_id, edge_type, job_facet) VALUES
                    (:id, :src, :tgt, :etype, :facet)
                """),
                    {
                        "id": str(_id(8300 + e_idx)),
                        "src": str(by_name[source]),
                        "tgt": str(by_name[target]),
                        "etype": etype,
                        "facet": json.dumps({"job": {"namespace": "airflow", "name": job}, "schedule": "0 2 * * *"}),
                    },
                )

            # Audit Events (30+ entries)
            AUDIT_ACTIONS = [
                ("user.login", "user", _id(201), "Login from 192.168.1.10"),
                ("user.login", "user", _id(202), "Login from 10.0.0.42"),
                ("user.login", "user", _id(203), "Login from 172.16.0.5"),
                ("user.login", "user", _id(204), "Login from 192.168.1.15"),
                ("user.login", "user", _id(205), "Login from 10.0.0.88"),
                ("rule.create", "rule", _id(201), "Created rule: Not Null: customer_id"),
                ("rule.create", "rule", _id(201), "Created rule: Unique: order_id"),
                ("rule.create", "rule", _id(202), "Created rule: Pattern: email format"),
                ("rule.update", "rule", _id(203), "Updated severity to critical"),
                ("rule.delete", "rule", _id(201), "Deleted deprecated rule"),
                ("scan.trigger", "source", _id(203), "Manual scan triggered for Production PostgreSQL"),
                ("scan.trigger", "source", _id(206), "Manual scan triggered for Analytics Snowflake"),
                ("scan.complete", "source", _id(203), "Scan completed: 50 assets discovered"),
                ("scan.trigger", "source", _id(202), "Scheduled scan for Data Lake S3"),
                ("incident.create", "incident", _id(201), "Created incident: Null Rate Spike"),
                ("incident.assign", "incident", _id(201), "Assigned incident to James Lee"),
                ("incident.update", "incident", _id(202), "Changed status to investigating"),
                ("incident.resolve", "incident", _id(204), "Resolved: HR Survey freshness issue"),
                ("classification.scan", "asset", _id(205), "Classification scan on customers table"),
                ("classification.override", "classification", _id(205), "Override: email → Confidential"),
                ("alert.configure", "alert_channel", _id(201), "Configured Slack alert channel"),
                ("alert.configure", "alert_channel", _id(201), "Configured PagerDuty integration"),
                ("source.create", "source", _id(206), "Added BigQuery Analytics source"),
                ("source.update", "source", _id(203), "Updated connection params for PostgreSQL"),
                ("source.test", "source", _id(203), "Connection test successful"),
                ("domain.create", "domain", _id(201), "Created domain: Finance"),
                ("domain.create", "domain", _id(202), "Created domain: Customer"),
                ("user.role_change", "user", _id(201), "Assigned Data Steward role to Priya"),
                ("report.generate", "report", _id(205), "Generated compliance report Q4"),
                ("report.export", "report", _id(201), "Exported trust score report as PDF"),
                ("monitor.create", "monitor", _id(203), "Created monitor for orders freshness"),
                ("user.login", "user", _id(206), "Login from 192.168.1.22"),
                ("user.login", "user", _id(207), "Login from 10.0.0.100"),
            ]
            prev_hash = "0" * 64
            # Inserted oldest first so that prev_hash follows time order.
            for ae_idx, (action, rtype, actor_id, desc) in enumerate(AUDIT_ACTIONS):
                row_data = f"{prev_hash}:{action}:{rtype}:{actor_id}:{desc}:{ae_idx}"
                row_hash = hashlib.sha256(row_data.encode()).hexdigest()
                await session.execute(
                    text("""
                    INSERT INTO audit_event (id, org_id, timestamp, actor_id, action, resource_type, resource_id, changes, prev_hash, row_hash) VALUES
                    (:id, :org_id, :ts, :actor, :action, :rtype, :rid, :changes, :prev, :hash)
                """),
                    {
                        "id": str(_id(8400 + ae_idx)),
                        "org_id": str(ORG_ID),
                        "ts": NOW - timedelta(hours=(len(AUDIT_ACTIONS) - ae_idx) * 2),
                        "actor": str(actor_id),
                        "action": action,
                        "rtype": rtype,
                        "rid": str(_id(8400 + ae_idx)),
                        "changes": json.dumps({"description": desc}),
                        "prev": prev_hash,
                        "hash": row_hash,
                    },
                )
                prev_hash = row_hash

            # Domains (5 domains with assets distributed)
            DOMAIN_DEFS = [
                (
                    _id(8500),
                    "Finance",
                    "Sarah Chen",
                    "Financial data assets and reporting",
                    {
                        "completeness": 0.25,
                        "accuracy": 0.25,
                        "consistency": 0.15,
                        "timeliness": 0.15,
                        "uniqueness": 0.10,
                        "validity": 0.10,
                    },
                ),
                (
                    _id(8501),
                    "Customer",
                    "James Lee",
                    "Customer-facing data and segmentation",
                    {
                        "completeness": 0.20,
                        "accuracy": 0.20,
                        "consistency": 0.20,
                        "timeliness": 0.15,
                        "uniqueness": 0.15,
                        "validity": 0.10,
                    },
                ),
                (
                    _id(8502),
                    "Analytics",
                    "Emily Davis",
                    "Analytics warehouse and ML models",
                    {
                        "completeness": 0.15,
                        "accuracy": 0.20,
                        "consistency": 0.15,
                        "timeliness": 0.20,
                        "uniqueness": 0.15,
                        "validity": 0.15,
                    },
                ),
                (
                    _id(8503),
                    "HR",
                    "Mike Johnson",
                    "Human resources and employee data",
                    {
                        "completeness": 0.20,
                        "accuracy": 0.20,
                        "consistency": 0.15,
                        "timeliness": 0.10,
                        "uniqueness": 0.20,
                        "validity": 0.15,
                    },
                ),
                (
                    _id(8504),
                    "Operations",
                    "Priya Sharma",
                    "Supply chain and inventory management",
                    {
                        "completeness": 0.15,
                        "accuracy": 0.15,
                        "consistency": 0.20,
                        "timeliness": 0.20,
                        "uniqueness": 0.15,
                        "validity": 0.15,
                    },
                ),
            ]
            for dom_id, dname, downer, ddesc, dweights in DOMAIN_DEFS:
                await session.execute(
                    text("""
                    INSERT INTO domain (id, org_id, name, owner, description, dimension_weights) VALUES
                    (:id, :org_id, :name, :owner, :desc, :weights)
                """),
                    {
                        "id": str(dom_id),
                        "org_id": str(ORG_ID),
                        "name": dname,
                        "owner": downer,
                        "desc": ddesc,
                        "weights": json.dumps(dweights),
                    },
                )

            # Domain-Asset assignments
            names = [table[0] for table in TABLES]
            da_counter = 0
            for dom_id, dom_name, *_ in DOMAIN_DEFS:
                for fqn_or_name in DOMAIN_ASSETS[dom_name]:
                    index = next(i for i, fqn in enumerate(names) if fqn.endswith(fqn_or_name))
                    await session.execute(
                        text("""
                        INSERT INTO domain_asset (id, domain_id, asset_id) VALUES (:id, :did, :aid)
                    """),
                        {"id": str(_id(8600 + da_counter)), "did": str(dom_id), "aid": str(asset_ids[index])},
                    )
                    da_counter += 1

            # Validation runs and results: an older clean run, then the latest one with failures
            FAILING_RULES = {0: ("23.4% null", "< 1% null"), 5: ("72h old", "< 24h"), 10: ("stddev 3.8", "< 3")}
            rules_by_asset: dict[int, list[int]] = {}
            for r_idx, rule in enumerate(RULES):
                rules_by_asset.setdefault(rule[3], []).append(r_idx)

            run_no = 0
            result_no = 0
            for days_ago, include_failures in ((1, False), (0, True)):
                run_at = NOW - timedelta(days=days_ago)
                for asset_idx, rule_indices in rules_by_asset.items():
                    job_id = _id(9100 + run_no)
                    run_id = _id(9200 + run_no)
                    failed = sum(1 for r in rule_indices if include_failures and r in FAILING_RULES)
                    await session.execute(
                        text("""
                        INSERT INTO job (id, org_id, job_type, status, created_at, completed_at)
                        VALUES (:id, :org_id, 'validation', 'completed', :at, :at)
                    """),
                        {"id": str(job_id), "org_id": str(ORG_ID), "at": run_at},
                    )
                    await session.execute(
                        text("""
                        INSERT INTO validation_run (id, job_id, asset_id, total_rules, passed, failed, error, created_at)
                        VALUES (:id, :job, :aid, :total, :passed, :failed, 0, :at)
                    """),
                        {
                            "id": str(run_id),
                            "job": str(job_id),
                            "aid": str(asset_ids[asset_idx]),
                            "total": len(rule_indices),
                            "passed": len(rule_indices) - failed,
                            "failed": failed,
                            "at": run_at,
                        },
                    )
                    for r_idx in rule_indices:
                        is_failure = include_failures and r_idx in FAILING_RULES
                        observed, expected = FAILING_RULES[r_idx] if is_failure else (None, None)
                        await session.execute(
                            text("""
                            INSERT INTO validation_result
                            (id, validation_run_id, rule_id, rule_version, status, observed_value, expected_value, created_at)
                            VALUES (:id, :run, :rule, 1, :status, :observed, :expected, :at)
                        """),
                            {
                                "id": str(_id(9300 + result_no)),
                                "run": str(run_id),
                                "rule": str(_id(3000 + r_idx)),
                                "status": "fail" if is_failure else "pass",
                                "observed": observed,
                                "expected": expected,
                                "at": run_at,
                            },
                        )
                        result_no += 1
                    run_no += 1

            points = await _seed_metrics(session, asset_ids)

            # Schema changes: before/after snapshots and the events they produced
            scan_job_id = _id(9500)
            await session.execute(
                text("""
                INSERT INTO job (id, org_id, job_type, status) VALUES (:id, :org_id, 'source_scan', 'completed')
            """),
                {"id": str(_id(9501)), "org_id": str(ORG_ID)},
            )
            await session.execute(
                text("""
                INSERT INTO scan_job (id, source_id, job_id, assets_discovered) VALUES (:id, :sid, :job, 3)
            """),
                {"id": str(scan_job_id), "sid": str(_id(101)), "job": str(_id(9501))},
            )

            orders = {c[0]: c[1] for c in COLUMNS_FOR_ORDERS}
            customers = {c[0]: c[1] for c in COLUMNS_FOR_CUSTOMERS}
            products = {"product_id": "bigint", "title": "varchar(200)", "price": "numeric(10,2)"}
            snapshots = [
                (0, {k: v for k, v in orders.items() if k != "channel"}, orders),
                (1, {**customers, "date_of_birth": "varchar(10)"}, customers),
                (2, {**products, "legacy_sku": "varchar(40)"}, {**products, "brand": "varchar(80)"}),
            ]
            for change_idx, (asset_idx, before, after) in enumerate(snapshots):
                for version, (columns, days_ago) in enumerate(((before, 7), (after, 1))):
                    body = json.dumps(columns, sort_keys=True)
                    await session.execute(
                        text("""
                        INSERT INTO schema_snapshot (id, asset_id, scan_job_id, schema_hash, columns_json, captured_at)
                        VALUES (:id, :aid, :scan, :hash, :columns, :at)
                    """),
                        {
                            "id": str(_id(9600 + change_idx * 2 + version)),
                            "aid": str(asset_ids[asset_idx]),
                            "scan": str(scan_job_id),
                            "hash": hashlib.sha256(body.encode()).hexdigest(),
                            "columns": body,
                            "at": NOW - timedelta(days=days_ago),
                        },
                    )
            for change_idx, (asset_idx, kind, column, previous, current, severity) in enumerate(SCHEMA_CHANGES):
                await session.execute(
                    text("""
                    INSERT INTO schema_change_event
                    (id, asset_id, detected_at, change_type, column_name, previous_value, current_value, severity)
                    VALUES (:id, :aid, :at, :kind, :column, :previous, :current, :severity)
                """),
                    {
                        "id": str(_id(9700 + change_idx)),
                        "aid": str(asset_ids[asset_idx]),
                        "at": NOW - timedelta(days=1, hours=change_idx),
                        "kind": kind,
                        "column": column,
                        "previous": previous,
                        "current": current,
                        "severity": severity,
                    },
                )

            # Alert channels. Disabled: their addresses are placeholders on real services,
            # so nothing may be sent to them until someone configures and enables them.
            channels = [
                ("Slack #data-alerts", "slack", {"webhook_url": "https://hooks.slack.com/services/xxx"}),
                ("PagerDuty On-Call", "pagerduty", {"routing_key": "xxx"}),
                ("Email — Data Team", "email", {"recipients": ["data-team@acme.com"]}),
            ]
            for ch_idx, (name, ch_type, config) in enumerate(channels):
                await session.execute(
                    text("""
                    INSERT INTO alert_channel (id, org_id, name, channel_type, configuration, enabled) VALUES
                    (:id, :org_id, :name, :ctype, :config, false)
                """),
                    {
                        "id": str(_id(7000 + ch_idx)),
                        "org_id": str(ORG_ID),
                        "name": name,
                        "ctype": ch_type,
                        "config": json.dumps(config),
                    },
                )

        if not password:
            print("Seeded users have no password. Set DTS_SEED_PASSWORD before seeding to let them sign in.")
        print(
            f"Seeded: 1 org, {len(OWNERS)} users, {len(ROLES)} roles, "
            f"{len(SOURCES)} sources, {len(TABLES)} assets, "
            f"{len(RULES)} rules, {len(ANOMALIES)} anomalies, "
            f"{len(incidents)} incidents, {len(channels)} alert channels, "
            f"4 sensitivity labels, {len(CLASSIFICATIONS)} classifications, "
            f"{len(LINEAGE)} lineage edges, {len(AUDIT_ACTIONS)} audit events, "
            f"{len(DOMAIN_DEFS)} domains, {da_counter} domain-asset links, "
            f"{result_no} validation results, {points} metric points, "
            f"{len(SCHEMA_CHANGES)} schema changes"
        )

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed(settings.DATABASE_URL))
