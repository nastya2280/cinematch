import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

from app.settings import Settings


@contextmanager
def connection(settings: Settings | None = None):
    settings = settings or Settings.from_env()
    args = {"connect_timeout": 5, "row_factory": dict_row}
    if not settings.database_url:
        args.update({
            key: value for key, name in {
                "host": "DB_HOST", "port": "DB_PORT", "dbname": "DB_NAME",
                "user": "DB_USER", "password": "DB_PASSWORD",
            }.items() if (value := os.environ.get(name))
        })
    with psycopg.connect(settings.database_url, **args) as db:
        yield db
