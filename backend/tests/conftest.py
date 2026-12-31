"""Shared fixtures.

Database tests need a disposable PostgreSQL database named by DTS_TEST_DATABASE_URL (its name must
contain "test", because every test empties it). Without that variable they are skipped.
"""

import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

TEST_DB = os.environ.get("DTS_TEST_DATABASE_URL", "")
if TEST_DB:
    if "test" not in TEST_DB.rsplit("/", 1)[-1]:
        raise RuntimeError("DTS_TEST_DATABASE_URL must point at a database with 'test' in its name")
    os.environ["DTS_DATABASE_URL"] = TEST_DB

# Settings are read at import time, so these come before any app import.
os.environ.setdefault("DTS_SECRET_KEY", "test-only-secret-key-0123456789-abcdefgh")
os.environ.setdefault("DTS_BCRYPT_ROUNDS", "4")
os.environ.setdefault("DTS_UPLOAD_DIR", tempfile.mkdtemp(prefix="dts_test_uploads_"))
for _name in ("DEFAULT", "ANONYMOUS", "EXPENSIVE", "UPLOAD", "LOGIN"):
    os.environ.setdefault(f"DTS_RATE_LIMIT_{_name}", "100000")

import fakeredis  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.auth import create_access_token, hash_password  # noqa: E402
from app.database import async_session_factory, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from app.models.asset import Asset, Column  # noqa: E402
from app.models.rule import Rule  # noqa: E402
from app.models.source import Source  # noqa: E402
from app.models.user import Role, User, UserRole  # noqa: E402
from app.services import redis_client  # noqa: E402

ORG_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def migrated_database():
    if not TEST_DB:
        pytest.skip("DTS_TEST_DATABASE_URL is not set")
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=BACKEND, check=True)


@pytest.fixture
async def mock_redis(monkeypatch):
    redis = fakeredis.FakeAsyncRedis(decode_responses=True)
    monkeypatch.setattr(redis_client, "_pool", redis)
    monkeypatch.setattr(app.state, "redis", redis, raising=False)
    yield redis
    await redis.aclose()


@pytest.fixture
async def database(migrated_database, mock_redis):
    """An empty database holding only the default organisation and the five roles."""
    tables = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))
        await connection.execute(
            text("INSERT INTO organization (id, name, slug) VALUES (:id, 'Test', 'test')"), {"id": ORG_ID}
        )
    async with async_session_factory() as session:
        session.add_all(
            [Role(org_id=ORG_ID, name=n, is_system=True) for n in ("admin", "steward", "engineer", "analyst", "viewer")]
        )
        await session.commit()


@pytest.fixture
async def db(database):
    async with async_session_factory() as session:
        yield session


@pytest.fixture
async def client(database):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def create_test_user(db):
    async def create(role: str = "admin", password: str | None = None):
        user = User(
            org_id=ORG_ID,
            email=f"{uuid.uuid4().hex[:10]}@example.com",
            display_name=role,
            password_hash=hash_password(password) if password else None,
        )
        db.add(user)
        await db.flush()
        role_id = (
            await db.execute(
                text("SELECT id FROM role WHERE org_id = :org AND name = :name"), {"org": ORG_ID, "name": role}
            )
        ).scalar_one()
        db.add(UserRole(user_id=user.id, role_id=role_id))
        await db.commit()
        token, _ = create_access_token(user.id, ORG_ID)
        return user, {"Authorization": f"Bearer {token}"}

    return create


@pytest.fixture
async def admin(create_test_user):
    """Authorization header of an administrator."""
    return (await create_test_user("admin"))[1]


@pytest.fixture
async def viewer(create_test_user):
    return (await create_test_user("viewer"))[1]


@pytest.fixture
def create_test_source(db):
    async def create(**values):
        values = {
            "org_id": ORG_ID,
            "name": f"source-{uuid.uuid4().hex[:8]}",
            "source_type": "postgresql",
            "connection_params": {},
            "status": "active",
        } | values
        source = Source(**values)
        db.add(source)
        await db.commit()
        return source

    return create


@pytest.fixture
def create_test_asset(db, create_test_source):
    async def create(columns: dict[str, str] | None = None, **values):
        name = values.pop("name", f"asset_{uuid.uuid4().hex[:8]}")
        source_id = values.pop("source_id", None) or (await create_test_source()).id
        asset = Asset(
            source_id=source_id,
            name=name,
            asset_type="table",
            fully_qualified_name=values.pop("fully_qualified_name", f"test.public.{name}"),
            **values,
        )
        db.add(asset)
        await db.flush()
        for position, (column, data_type) in enumerate((columns or {}).items(), 1):
            db.add(
                Column(asset_id=asset.id, name=column, data_type=data_type, ordinal_position=position, is_nullable=True)
            )
        await db.commit()
        return asset

    return create


@pytest.fixture
def create_test_rule(db):
    async def create(asset, rule_type: str = "not_null", parameters: dict | None = None, **values):
        rule = Rule(
            org_id=ORG_ID,
            asset_id=asset.id,
            rule_type=rule_type,
            parameters=parameters or {},
            name=values.pop("name", f"rule-{uuid.uuid4().hex[:8]}"),
            severity=values.pop("severity", "high"),
            **values,
        )
        db.add(rule)
        await db.commit()
        return rule

    return create


@pytest.fixture
def mock_smtp(monkeypatch):
    sent: list = []

    async def send(message, **_kwargs):
        sent.append(message)

    monkeypatch.setattr("aiosmtplib.send", send)
    return sent


@pytest.fixture
def mock_llm_client(monkeypatch):
    prompts: list[str] = []

    async def call(prompt, model, max_tokens):
        from app.ml.explainer import _parse_response

        prompts.append(prompt)
        return _parse_response(
            "SUMMARY: upstream job failed\nHYPOTHESES:\n- [HIGH] late load | Evidence: gap\nACTIONS:\n- check the job"
        )

    monkeypatch.setattr("app.ml.explainer._call_openai", call)
    return prompts
