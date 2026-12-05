from pathlib import Path

from app.db import connection

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = (
    ("001_catalog", (ROOT / "schema.sql", ROOT / "enrich.sql")),
    ("002_backend", (ROOT / "migrations" / "002_backend.sql",)),
    ("003_preference_filters", (ROOT / "migrations" / "003_preference_filters.sql",)),
)


def migrate():
    with connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(735104222)")
        db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        for version, files in MIGRATIONS:
            if db.execute("SELECT 1 FROM schema_migrations WHERE version=%s", (version,)).fetchone():
                continue
            for file in files:
                db.execute(file.read_text(encoding="utf-8"))
            db.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (version,))


if __name__ == "__main__":
    migrate()
