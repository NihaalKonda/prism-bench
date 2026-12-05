from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, event
from sqlmodel import Session as DBSession
from sqlmodel import SQLModel, create_engine

from .settings import Settings

_engine: Engine | None = None


def init_db(settings: Settings) -> Engine:
    global _engine
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{settings.db_path}", connect_args={"check_same_thread": False}
    )

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    from . import models  # noqa: F401  (registers the tables)

    SQLModel.metadata.create_all(engine)
    _engine = engine
    return engine


def get_engine() -> Engine:
    if _engine is None:
        raise RuntimeError("Database not initialised")
    return _engine


@contextmanager
def db() -> Iterator[DBSession]:
    with DBSession(get_engine(), expire_on_commit=False) as session:
        yield session
