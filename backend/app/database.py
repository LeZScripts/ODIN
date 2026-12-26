"""Short transactions keep history readable while agents wait on providers."""
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, Column, Integer, MetaData, String, Table, create_engine, select

metadata = MetaData()
runs = Table(
    "runs", metadata,
    Column("id", Integer, primary_key=True),
    Column("query", String, nullable=False),
    Column("status", String, nullable=False),
    Column("stage", String, default="planner"),
    Column("current", Integer),
    Column("tasks", JSON, default=list),
    Column("results", JSON, default=list),
    Column("review", JSON),
    Column("answer", String),
    Column("error", String),
    Column("created_at", String, nullable=False),
    Column("finished_at", String),
)
c = runs.c
summary = select(c.id, c.query, c.status, c.stage, c.created_at, c.finished_at)


def now():
    return datetime.now(timezone.utc).isoformat()


class History:
    def __init__(self, path=Path(__file__).resolve().parents[1] / "odin.db"):
        self.engine = create_engine(f"sqlite:///{path}")

    def start(self):
        metadata.create_all(self.engine)
        with self.engine.begin() as conn:
            conn.execute(runs.update().where(c.status == "running").values(
                status="failed", error="Server restarted during execution.", finished_at=now()))

    def create(self, query):
        with self.engine.begin() as conn:
            key = conn.execute(runs.insert().values(
                query=query, status="running", created_at=now())).inserted_primary_key[0]
            return dict(conn.execute(summary.where(c.id == key)).mappings().one())

    def save(self, key, **changes):
        with self.engine.begin() as conn:
            conn.execute(runs.update().where(c.id == key).values(**changes))

    def get(self, key):
        with self.engine.connect() as conn:
            return conn.execute(select(runs).where(c.id == key)).mappings().first()

    def recent(self, limit, offset):
        with self.engine.connect() as conn:
            return conn.execute(summary.order_by(c.id.desc()).limit(limit).offset(offset)).mappings().all()
