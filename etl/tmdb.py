import os
import time
from contextlib import contextmanager

import psycopg2
import requests
from dotenv import load_dotenv

load_dotenv()


@contextmanager
def connect():
    params = {"connect_timeout": 5}
    dsn = os.getenv("DATABASE_URL", "")
    if not dsn:
        params.update({key: value for key, name in {
            "host": "DB_HOST", "port": "DB_PORT", "dbname": "DB_NAME",
            "user": "DB_USER", "password": "DB_PASSWORD",
        }.items() if (value := os.environ.get(name))})
    conn = psycopg2.connect(dsn, **params)
    try:
        yield conn
    finally:
        conn.close()


def tmdb_get(path, **params):
    token = os.getenv("TMDB_TOKEN")
    if not token:
        raise RuntimeError("Set TMDB_TOKEN before running a catalog import")
    params.setdefault("language", "ru-RU")
    with requests.Session() as session:
        session.headers.update({"Authorization": f"Bearer {token}", "Accept": "application/json"})
        for attempt in range(5):
            try:
                response = session.get("https://api.themoviedb.org/3" + path, params=params, timeout=(5, 15))
            except (requests.Timeout, requests.ConnectionError):
                if attempt == 4:
                    raise
            else:
                if response.status_code != 429 and response.status_code < 500 or attempt == 4:
                    response.raise_for_status()
                    payload = response.json()
                    if not isinstance(payload, dict):
                        raise ValueError(f"TMDB returned an unexpected response for {path}")
                    return payload
                retry_after = response.headers.get("Retry-After", "")
                if retry_after.isascii() and retry_after.isdecimal() and len(retry_after) < 10:
                    time.sleep(min(60, max(1, int(retry_after))))
                    continue
            time.sleep(min(2 ** attempt, 16))
