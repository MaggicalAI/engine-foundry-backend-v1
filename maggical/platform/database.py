from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from maggical.platform.config import get_settings
from maggical.platform.db_models import Base


def make_engine(database_url: str | None = None) -> Engine:
    url = database_url or get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, future=True)


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def initialize_database() -> None:
    if get_settings().auto_create_tables:
        url = get_settings().database_url
        if url.startswith("sqlite:///") and not url.startswith("sqlite:///:memory:"):
            path = Path(urlparse(url).path.lstrip("/"))
            if path.parent != Path("."):
                path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(bind=engine)


def session_scope() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
