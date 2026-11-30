"""Optional async database foundation for the PostgreSQL pilot.

The current demo remains SQLite-backed. This module is intentionally not
imported by the request routers until the pilot migration is complete.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class DatabaseSettings:
    url: str

    @classmethod
    def from_environment(cls) -> "DatabaseSettings":
        return cls(os.getenv("DATABASE_URL", "sqlite:///./asha-demo.sqlite3"))

    @property
    def is_postgres(self) -> bool:
        return self.url.startswith("postgresql")


def create_async_session_factory(settings: DatabaseSettings | None = None):
    """Build an async SQLAlchemy session factory for pilot code paths."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    resolved = settings or DatabaseSettings.from_environment()
    url = resolved.url
    if url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url.removeprefix("postgresql://")
    elif url.startswith("sqlite://"):
        url = url.replace("sqlite://", "sqlite+aiosqlite://", 1)
    engine = create_async_engine(url, pool_pre_ping=True)
    return engine, async_sessionmaker(engine, expire_on_commit=False)
