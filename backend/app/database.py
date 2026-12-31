from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from app.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DATABASE_ECHO,
    pool_size=10,
    max_overflow=20,
    pool_timeout=30,
    pool_recycle=1800,
)


class _TrackedSession(Session):
    """Remembers which tables a transaction wrote, so cached reads of them can be dropped."""


@event.listens_for(_TrackedSession, "after_flush")
def _track_flush(session: Session, _context) -> None:
    touched = session.info.setdefault("touched", set())
    for obj in (*session.new, *session.dirty, *session.deleted):
        touched.add(obj.__tablename__)


@event.listens_for(_TrackedSession, "do_orm_execute")
def _track_bulk(state) -> None:
    if (state.is_insert or state.is_update or state.is_delete) and state.bind_mapper is not None:
        state.session.info.setdefault("touched", set()).add(state.bind_mapper.local_table.name)


class AppSession(AsyncSession):
    """On commit, invalidates affected cache entries and then publishes the queued events.

    Publishing after the commit means a subscriber never hears about data it cannot read yet.
    """

    sync_session_class = _TrackedSession

    async def commit(self) -> None:
        await super().commit()
        touched = self.info.pop("touched", set())
        events = self.info.pop("events", [])
        if touched:
            from app.services.cache import invalidate_tables

            await invalidate_tables(touched)
        if events:
            from app.services.event_bus import publish

            for queued in events:
                await publish(queued)

    async def rollback(self) -> None:
        self.info.pop("touched", None)
        self.info.pop("events", None)
        await super().rollback()


async_session_factory = async_sessionmaker(engine, class_=AppSession, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
