from collections.abc import Iterator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from ..config import data_dir
from .models import Base

SessionLocal = sessionmaker(expire_on_commit=False)
_engine = None


def init_db() -> None:
    global _engine
    root = data_dir()
    (root / "uploads").mkdir(parents=True, exist_ok=True)
    if _engine is not None:
        _engine.dispose()
    _engine = create_engine(
        f"sqlite:///{(root / 'invoiceflow.db').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 15},
    )

    @event.listens_for(_engine, "connect")
    def _pragmas(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA secure_delete=ON")  # deleted invoices leave no residue

    Base.metadata.create_all(_engine)
    _add_missing_columns(_engine)
    SessionLocal.configure(bind=_engine)


def _add_missing_columns(engine) -> None:
    """create_all never alters a table, so databases made by older versions are upgraded here."""
    existing = {column["name"] for column in inspect(engine).get_columns("invoices")}
    with engine.begin() as connection:
        for name, kind in (("customer", "VARCHAR(200)"), ("description", "VARCHAR(500)")):
            if name not in existing:
                connection.execute(text(f"ALTER TABLE invoices ADD COLUMN {name} {kind}"))


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
