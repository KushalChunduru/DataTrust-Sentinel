"""Seed the database with demo data matching the frontend mock data.

Usage: python -m scripts.seed_data
"""

import asyncio
import hashlib
import json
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
            existing = await session.execute(text("SELECT COUNT(*) FROM source"))
            if existing.scalar() > 0:
                print("Database already seeded. Skipping.")
                return

            # Organization
            await session.execute(text("""
                INSERT INTO organization (id, name, slug, settings) VALUES
                (:id, :name, :slug, :settings)
                ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, slug = EXCLUDED.slug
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

            # Sensitivity Labels
            SENSITIVITY_LABELS = [
                {"id": _id(8001), "name": "Public", "category": "Public", "regulation": None},
                {"id": _id(8002), "name": "Internal", "category": "Internal", "regulation": "GDPR"},
                {"id": _id(8003), "name": "Confidential", "category": "Confidential", "regulation": "GDPR,DPDP Act 2023"},
                {"id": _id(8004), "name": "Restricted", "category": "Restricted", "regulation": "GDPR,DPDP Act 2023,HIPAA,PCI DSS"},
            ]
            for sl in SENSITIVITY_LABELS:
                await session.execute(text("""
                    INSERT INTO sensitivity_label (id, org_id, name, category, regulation) VALUES
                    (:id, :org_id, :name, :category, :regulation)
                """), {
                    "id": str(sl["id"]), "org_id": str(ORG_ID),
                    "name": sl["name"], "category": sl["category"], "regulation": sl["regulation"],
                })

            # Job for classification results
            classification_job_id = _id(9001)
            await session.execute(text("""
                INSERT INTO job (id, org_id, job_type, status) VALUES (:id, :org_id, 'classification_scan', 'completed')
            """), {"id": str(classification_job_id), "org_id": str(ORG_ID)})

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
                await session.execute(text("""
                    INSERT INTO "column" (id, asset_id, name, data_type, ordinal_position, is_nullable, is_primary_key)
                    VALUES (:id, :aid, :name, :dtype, :pos, true, false)
                """), {
                    "id": str(_id(5200 + col_idx)), "aid": str(asset_ids[asset_idx]),
                    "name": cname, "dtype": ctype, "pos": col_idx + 1,
                })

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
                (0, 5008, 8004, 0.62, "card_number"),
                (3, 5200, 8004, 0.99, "card_number"),
                (3, 5201, 8003, 0.92, "email"),
                (5, 5202, 8004, 0.96, "ssn"),
                (5, 5203, 8004, 0.84, "financial"),
                (30, 5204, 8003, 0.90, "email"),
                (30, 5205, 8003, 0.89, "phone"),
            ]
            label_names = {int(str(sl["id"])[-12:]): sl["name"] for sl in SENSITIVITY_LABELS}
            for cls_idx, (asset_idx, column_no, label_no, confidence, dtype) in enumerate(CLASSIFICATIONS):
                await session.execute(text("""
                    INSERT INTO classification (id, asset_id, column_id, job_id, label_id, confidence, engine) VALUES
                    (:id, :aid, :col_id, :job_id, :label_id, :confidence, :engine)
                """), {
                    "id": str(_id(8200 + cls_idx)), "aid": str(asset_ids[asset_idx]),
                    "col_id": str(_id(column_no)), "job_id": str(classification_job_id),
                    "label_id": str(_id(label_no)), "confidence": confidence,
                    "engine": f"name:{dtype}",
                })
                await session.execute(
                    text('UPDATE "column" SET sensitivity_label = :label WHERE id = :id'),
                    {"label": label_names[label_no], "id": str(_id(column_no))},
                )

            # Lineage Edges (15 edges forming a DAG: sources → transforms → tables → ML → dashboard)
            # DAG: 3 sources → 3 staging transforms → 4 core tables → 2 ML models → 1 dashboard
            # Using asset_ids indices from TABLES list
            LINEAGE_EDGES = [
                # Raw sources → staging transforms (analytics views)
                (asset_ids[0], asset_ids[10], "transform"),    # orders → daily_revenue
                (asset_ids[1], asset_ids[11], "transform"),    # customers → customer_segments
                (asset_ids[2], asset_ids[12], "transform"),    # products → product_performance
                (asset_ids[4], asset_ids[13], "transform"),    # inventory → inventory_forecast
                (asset_ids[5], asset_ids[14], "transform"),    # employees → employee_metrics
                # Core tables feeding into analytics
                (asset_ids[3], asset_ids[10], "transform"),    # payments → daily_revenue
                (asset_ids[0], asset_ids[12], "transform"),    # orders → product_performance
                (asset_ids[1], asset_ids[27], "transform"),    # customers → conversions
                # Analytics → ML models
                (asset_ids[11], asset_ids[44], "ml_input"),    # customer_segments → churn_prediction
                (asset_ids[10], asset_ids[45], "ml_input"),    # daily_revenue → ltv_model
                (asset_ids[27], asset_ids[45], "ml_input"),    # conversions → ltv_model
                (asset_ids[11], asset_ids[45], "ml_input"),    # customer_segments → ltv_model
                # ML models → reporting dashboard
                (asset_ids[44], asset_ids[38], "report"),      # churn_prediction → financial_summary
                (asset_ids[45], asset_ids[38], "report"),      # ltv_model → financial_summary
                # Cross-source lineage
                (asset_ids[15], asset_ids[26], "transform"),   # clickstream → web_sessions
            ]
            for e_idx, (src_id, tgt_id, etype) in enumerate(LINEAGE_EDGES):
                await session.execute(text("""
                    INSERT INTO lineage_edge (id, source_asset_id, target_asset_id, edge_type, job_facet) VALUES
                    (:id, :src, :tgt, :etype, :facet)
                """), {
                    "id": str(_id(8300 + e_idx)), "src": str(src_id), "tgt": str(tgt_id),
                    "etype": etype,
                    "facet": json.dumps({"pipeline": "nightly_etl", "schedule": "0 2 * * *"}),
                })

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
                await session.execute(text("""
                    INSERT INTO audit_event (id, org_id, timestamp, actor_id, action, resource_type, resource_id, changes, prev_hash, row_hash) VALUES
                    (:id, :org_id, :ts, :actor, :action, :rtype, :rid, :changes, :prev, :hash)
                """), {
                    "id": str(_id(8400 + ae_idx)), "org_id": str(ORG_ID),
                    "ts": NOW - timedelta(hours=(len(AUDIT_ACTIONS) - ae_idx) * 2),
                    "actor": str(actor_id), "action": action,
                    "rtype": rtype, "rid": str(_id(8400 + ae_idx)),
                    "changes": json.dumps({"description": desc}),
                    "prev": prev_hash, "hash": row_hash,
                })
                prev_hash = row_hash

            # Domains (5 domains with assets distributed)
            DOMAIN_DEFS = [
                (_id(8500), "Finance", "Sarah Chen", "Financial data assets and reporting", {"completeness": 0.25, "accuracy": 0.25, "consistency": 0.15, "timeliness": 0.15, "uniqueness": 0.10, "validity": 0.10}),
                (_id(8501), "Customer", "James Lee", "Customer-facing data and segmentation", {"completeness": 0.20, "accuracy": 0.20, "consistency": 0.20, "timeliness": 0.15, "uniqueness": 0.15, "validity": 0.10}),
                (_id(8502), "Analytics", "Emily Davis", "Analytics warehouse and ML models", {"completeness": 0.15, "accuracy": 0.20, "consistency": 0.15, "timeliness": 0.20, "uniqueness": 0.15, "validity": 0.15}),
                (_id(8503), "HR", "Mike Johnson", "Human resources and employee data", {"completeness": 0.20, "accuracy": 0.20, "consistency": 0.15, "timeliness": 0.10, "uniqueness": 0.20, "validity": 0.15}),
                (_id(8504), "Operations", "Priya Sharma", "Supply chain and inventory management", {"completeness": 0.15, "accuracy": 0.15, "consistency": 0.20, "timeliness": 0.20, "uniqueness": 0.15, "validity": 0.15}),
            ]
            for dom_id, dname, downer, ddesc, dweights in DOMAIN_DEFS:
                await session.execute(text("""
                    INSERT INTO domain (id, org_id, name, owner, description, dimension_weights) VALUES
                    (:id, :org_id, :name, :owner, :desc, :weights)
                """), {
                    "id": str(dom_id), "org_id": str(ORG_ID),
                    "name": dname, "owner": downer, "desc": ddesc,
                    "weights": json.dumps(dweights),
                })

            # Domain-Asset assignments
            DOMAIN_ASSETS = {
                _id(8500): [0, 3, 9, 10, 23, 35, 38, 39, 45],       # Finance
                _id(8501): [1, 11, 15, 18, 25, 26, 28, 29, 42, 44],  # Customer
                _id(8502): [10, 11, 12, 13, 14, 26, 27, 28, 44, 45], # Analytics
                _id(8503): [5, 6, 14, 36],                            # HR
                _id(8504): [2, 4, 7, 8, 13, 24, 37, 41],             # Operations
            }
            da_counter = 0
            for dom_id, asset_indices in DOMAIN_ASSETS.items():
                for aidx in asset_indices:
                    if aidx < len(asset_ids):
                        await session.execute(text("""
                            INSERT INTO domain_asset (id, domain_id, asset_id) VALUES (:id, :did, :aid)
                        """), {
                            "id": str(_id(8600 + da_counter)),
                            "did": str(dom_id), "aid": str(asset_ids[aidx]),
                        })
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
                    await session.execute(text("""
                        INSERT INTO job (id, org_id, job_type, status, created_at, completed_at)
                        VALUES (:id, :org_id, 'validation', 'completed', :at, :at)
                    """), {"id": str(job_id), "org_id": str(ORG_ID), "at": run_at})
                    await session.execute(text("""
                        INSERT INTO validation_run (id, job_id, asset_id, total_rules, passed, failed, error, created_at)
                        VALUES (:id, :job, :aid, :total, :passed, :failed, 0, :at)
                    """), {
                        "id": str(run_id), "job": str(job_id), "aid": str(asset_ids[asset_idx]),
                        "total": len(rule_indices), "passed": len(rule_indices) - failed,
                        "failed": failed, "at": run_at,
                    })
                    for r_idx in rule_indices:
                        is_failure = include_failures and r_idx in FAILING_RULES
                        observed, expected = FAILING_RULES[r_idx] if is_failure else (None, None)
                        await session.execute(text("""
                            INSERT INTO validation_result
                            (id, validation_run_id, rule_id, rule_version, status, observed_value, expected_value, created_at)
                            VALUES (:id, :run, :rule, 1, :status, :observed, :expected, :at)
                        """), {
                            "id": str(_id(9300 + result_no)), "run": str(run_id),
                            "rule": str(_id(3000 + r_idx)),
                            "status": "failed" if is_failure else "passed",
                            "observed": observed, "expected": expected, "at": run_at,
                        })
                        result_no += 1
                    run_no += 1

            # Metric timeseries and trust score history, 30 daily points per asset
            METRICS = [
                (_id(9400), "row_count", "Row Count", "rows", "volume"),
                (_id(9401), "null_rate", "Null Rate", "percent", "quality"),
                (_id(9402), "trust_score", "Trust Score", "score", "quality"),
            ]
            for def_id, name, display, unit, pillar in METRICS:
                await session.execute(text("""
                    INSERT INTO metric_definition (id, name, display_name, unit, pillar, level, exact_or_approx)
                    VALUES (:id, :name, :display, :unit, :pillar, 'table', 'exact')
                """), {"id": str(def_id), "name": name, "display": display, "unit": unit, "pillar": pillar})

            points = []
            for asset_idx, table in enumerate(TABLES):
                score = (await session.execute(
                    text("SELECT quality_score FROM asset WHERE id = :id"), {"id": str(asset_ids[asset_idx])}
                )).scalar()
                rows = table[4] or 100000
                for days_ago in range(30):
                    wobble = ((asset_idx + days_ago) % 7) - 3
                    values = (
                        round(rows * (1 - days_ago * 0.002 + wobble * 0.001)),
                        round(max(0.0, 1.0 + wobble * 0.2), 2),
                        round(min(100.0, max(0.0, score + (wobble * 0.5 if days_ago else 0))), 1),
                    )
                    for (def_id, *_), value in zip(METRICS, values):
                        points.append({
                            "id": str(uuid.uuid5(def_id, f"{asset_idx}:{days_ago}")),
                            "aid": str(asset_ids[asset_idx]), "mdef": str(def_id),
                            "value": float(value), "at": NOW - timedelta(days=days_ago),
                        })
            await session.execute(text("""
                INSERT INTO metric_value (id, asset_id, metric_def_id, value, measured_at)
                VALUES (:id, :aid, :mdef, :value, :at)
            """), points)

            # Schema changes, recorded as before/after snapshots per asset
            SCHEMA_CHANGES = [
                (0, {"channel": "varchar(20)"}, {}),
                (1, {"date_of_birth": "date"}, {"date_of_birth": "varchar(10)"}),
                (2, {}, {"legacy_sku": "varchar(40)"}),
            ]
            scan_job_id = _id(9500)
            await session.execute(text("""
                INSERT INTO job (id, org_id, job_type, status) VALUES (:id, :org_id, 'source_scan', 'completed')
            """), {"id": str(_id(9501)), "org_id": str(ORG_ID)})
            await session.execute(text("""
                INSERT INTO scan_job (id, source_id, job_id, assets_discovered) VALUES (:id, :sid, :job, 3)
            """), {"id": str(scan_job_id), "sid": str(_id(101)), "job": str(_id(9501))})

            base_columns = {
                0: {c[0]: c[1] for c in COLUMNS_FOR_ORDERS},
                1: {c[0]: c[1] for c in COLUMNS_FOR_CUSTOMERS},
                2: {"product_id": "bigint", "title": "varchar(200)", "price": "numeric(10,2)"},
            }
            for change_idx, (asset_idx, added, previous) in enumerate(SCHEMA_CHANGES):
                after = {**base_columns[asset_idx], **added}
                before = {k: v for k, v in after.items() if k not in added or k in previous}
                before.update(previous)
                if asset_idx == 2:
                    after = base_columns[asset_idx]
                for version, (columns, days_ago) in enumerate(((before, 7), (after, 1))):
                    body = json.dumps(columns, sort_keys=True)
                    await session.execute(text("""
                        INSERT INTO schema_snapshot (id, asset_id, scan_job_id, schema_hash, columns_json, captured_at)
                        VALUES (:id, :aid, :scan, :hash, :columns, :at)
                    """), {
                        "id": str(_id(9600 + change_idx * 2 + version)), "aid": str(asset_ids[asset_idx]),
                        "scan": str(scan_job_id), "hash": hashlib.sha256(body.encode()).hexdigest(),
                        "columns": body, "at": NOW - timedelta(days=days_ago),
                    })

            # Alert channels
            channels = [
                ("Slack #data-alerts", "slack", {"webhook_url": "https://hooks.slack.com/services/xxx"}),
                ("PagerDuty On-Call", "pagerduty", {"routing_key": "xxx"}),
                ("Email — Data Team", "email", {"to": ["data-team@acme.com"]}),
            ]
            for ch_idx, (name, ch_type, config) in enumerate(channels):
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
              f"{len(incidents)} incidents, {len(channels)} alert channels, "
              f"4 sensitivity labels, {len(CLASSIFICATIONS)} classifications, "
              f"{len(LINEAGE_EDGES)} lineage edges, {len(AUDIT_ACTIONS)} audit events, "
              f"{len(DOMAIN_DEFS)} domains, {da_counter} domain-asset links, "
              f"{result_no} validation results, {len(points)} metric points, "
              f"{len(SCHEMA_CHANGES)} schema changes")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed(settings.DATABASE_URL))
