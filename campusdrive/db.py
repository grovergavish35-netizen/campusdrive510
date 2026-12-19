from pathlib import Path
import sqlite3

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from .models import Base


SessionFactory = sessionmaker[Session]


def create_database(
    database_url: str
) -> tuple[Engine, SessionFactory]:

    url = make_url(database_url)

    if (
        url.get_backend_name() != "sqlite"
        or not url.database
        or url.database == ":memory:"
    ):
        raise ValueError("Persistent SQLite database required")

    Path(url.database).parent.mkdir(
        parents=True,
        exist_ok=True
    )

    engine = create_engine(
        database_url,
        connect_args={
            "check_same_thread": False,
            "timeout": 30
        }
    )

    @event.listens_for(engine, "connect")
    def set_pragmas(
        connection: sqlite3.Connection,
        _: object
    ) -> None:

        cursor = connection.cursor()

        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
        finally:
            cursor.close()

    return engine, sessionmaker(
        bind=engine,
        expire_on_commit=False
    )


def initialize_database(engine: Engine) -> None:

    with engine.connect() as connection:
        connection.exec_driver_sql("PRAGMA journal_mode=WAL")

    Base.metadata.create_all(engine)