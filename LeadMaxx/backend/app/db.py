import os
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.engine import URL

SCHEMA = "leadmaxx"
metadata = MetaData(schema=SCHEMA)


@lru_cache
def engine() -> Engine:
    url = URL.create(
        "postgresql+psycopg",
        username=os.environ["APP_DATABASE_USER"],
        password=os.environ["APP_DATABASE_PASSWORD"],
        host=os.environ.get("PGHOST", "127.0.0.1"),
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "leadmaxx"),
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 3},
    )
