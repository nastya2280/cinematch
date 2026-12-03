import argparse
import logging
import time

from psycopg2.extras import execute_values

from data_quality import ingest_page
from etl.tmdb import connect, tmdb_get

logger = logging.getLogger(__name__)


def load(conn, start_page, pages):
    cur = conn.cursor()

    # 1. Жанры (сначала, потому что movie_genres ссылается на них)
    genres = tmdb_get("/genre/movie/list")["genres"]
    execute_values(
        cur,
        """INSERT INTO genres (id, name) VALUES %s
           ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name""",
        [(g["id"], g["name"]) for g in genres],
    )
    conn.commit()
    print(f"Жанров загружено: {len(genres)}")

    # 2. Фильмы постранично
    last_page = min(500, start_page + pages - 1)
    for page in range(start_page, last_page + 1):
        data = tmdb_get(
            "/discover/movie",
            sort_by="vote_count.desc",
            include_adult="false",
            page=page,
        )

        if page > data.get("total_pages", last_page):
            break
        result = ingest_page(conn, data, {g["id"] for g in genres}, logger)
        print(f"Принято: {result['accepted']}; отклонено: {result['rejected']}")

        print(f"Страница {page}/{last_page} готова")
        time.sleep(0.25)  # не нагружаем API

    cur.close()
    print("Готово!")


def main():
    parser = argparse.ArgumentParser(description="Load TMDB movie catalog into PostgreSQL")
    parser.add_argument("--start-page", type=int, default=1)
    parser.add_argument("--pages", type=int, default=50)
    args = parser.parse_args()
    if not 1 <= args.start_page <= 500 or not 1 <= args.pages <= 500:
        parser.error("page values must be between 1 and 500")
    with connect() as db:
        load(db, args.start_page, args.pages)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()