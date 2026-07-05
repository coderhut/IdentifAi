from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy import text
from sqlalchemy.orm import DeclarativeBase

from config import settings

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    """FastAPI dependency that yields a DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create all tables on startup if they don't exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                """
                ALTER TABLE detection_logs
                ADD COLUMN IF NOT EXISTS source_id INTEGER REFERENCES video_sources(id) ON DELETE SET NULL,
                ADD COLUMN IF NOT EXISTS job_id INTEGER REFERENCES processing_jobs(id) ON DELETE SET NULL
                """
            )
        )
        await conn.execute(
            text(
                """
                ALTER TABLE alert_log
                ADD COLUMN IF NOT EXISTS source_id INTEGER REFERENCES video_sources(id) ON DELETE SET NULL,
                ADD COLUMN IF NOT EXISTS job_id INTEGER REFERENCES processing_jobs(id) ON DELETE SET NULL
                """
            )
        )
