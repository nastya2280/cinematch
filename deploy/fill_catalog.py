"""Наполняет каталог после запуска сайта. Прерванную загрузку продолжает при следующем старте.

С TMDB_TOKEN загружает до 5000 фильмов, без него ставит демонстрационный каталог.
"""
import logging
import os
import time
from pathlib import Path

from etl.enrich_movies import enrich
from etl.load_movies import load
from etl.tmdb import connect

logger = logging.getLogger("fill_catalog")
DEMO = Path(__file__).resolve().parents[1] / "frontend" / "demo_catalog.sql"
IS_DEMO = "id BETWEEN 1900000000 AND 1900999999"
PAGES = 250  # по 20 фильмов


def count(db, where="true"):
    return db.execute(f"SELECT count(*) FROM movies WHERE {where}").fetchone()[0]


def fill():
    with connect() as db:
        if not os.getenv("TMDB_TOKEN", "").strip():
            if count(db) == 0:
                db.execute(DEMO.read_text(encoding="utf-8"))
                logger.info("Загружен демонстрационный каталог: TMDB_TOKEN не задан")
            return
        real = count(db, f"NOT ({IS_DEMO})")
        if real < PAGES * 20 * 0.9:
            load(db, 1, PAGES)
        db.execute(f"DELETE FROM movies WHERE {IS_DEMO}")
        # Выдуманных людей, которых кто-то добавил в предпочтения, оставляем.
        db.execute(f"""DELETE FROM people p WHERE p.{IS_DEMO} AND NOT EXISTS (
            SELECT 1 FROM preferences f WHERE p.id IN (f.actor_id, f.director_id))""")
        db.commit()
        enrich(db, PAGES * 20, False, 0)
        logger.info("Каталог TMDB готов, фильмов: %s", count(db))


def main():
    logging.basicConfig(level=logging.INFO)
    for attempt in range(5):
        try:
            return fill()
        except Exception as error:  # сайт должен работать, даже если TMDB недоступен
            logger.error("Каталог не загружен (%s), попытка %s из 5", type(error).__name__, attempt + 1)
            time.sleep(30 * (attempt + 1))


if __name__ == "__main__":
    main()
