import argparse
import logging
import time

import requests

from etl.tmdb import connect, tmdb_get

logger = logging.getLogger(__name__)


def save_people(cur, movie_id, people, cast=False):
    for person in people:
        person_id, name = person.get("id"), person.get("name")
        if type(person_id) is not int or person_id <= 0 or not isinstance(name, str) or not name.strip():
            continue
        cur.execute("""
            INSERT INTO people (id,name,profile_path) VALUES (%s,%s,%s)
            ON CONFLICT (id) DO UPDATE SET name=EXCLUDED.name,profile_path=EXCLUDED.profile_path
            """, (person_id, name, person.get("profile_path")))
        if cast:
            cur.execute("""
                INSERT INTO movie_cast (movie_id,person_id,character,cast_order) VALUES (%s,%s,%s,%s)
                ON CONFLICT DO NOTHING
                """, (movie_id, person_id, person.get("character"), person.get("order")))
        else:
            cur.execute("INSERT INTO movie_directors (movie_id,person_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
                        (movie_id, person_id))


def enrich(conn, limit, refresh, min_votes):
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id FROM movies WHERE (%s OR details_loaded_at IS NULL)
                AND COALESCE(vote_count, 0) >= %s ORDER BY vote_count DESC NULLS LAST, id LIMIT %s
                """, (refresh, min_votes, limit))
            ids = [row[0] for row in cur.fetchall()]

    loaded = skipped = 0
    for movie_id in ids:
        try:
            details = tmdb_get(f"/movie/{movie_id}", append_to_response="credits")
        except requests.HTTPError as error:
            if error.response is None or error.response.status_code != 404:
                raise
            logger.warning("movie_id=%s skipped: TMDB returned 404", movie_id)
            skipped += 1
            continue
        runtime = details.get("runtime")
        if type(runtime) is not int or not 1 <= runtime <= 1440:
            runtime = None
            skipped += 1
            logger.warning("movie_id=%s has no valid runtime", movie_id)
        else:
            loaded += 1
        credits = details.get("credits") or {}
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("""
                    UPDATE movies SET runtime=%s,tagline=%s,
                    overview=COALESCE(NULLIF(%s,''),overview),details_loaded_at=now() WHERE id=%s
                    """, (runtime, details.get("tagline") or None, details.get("overview"), movie_id))
                cur.execute("DELETE FROM movie_cast WHERE movie_id=%s", (movie_id,))
                cur.execute("DELETE FROM movie_directors WHERE movie_id=%s", (movie_id,))
                save_people(cur, movie_id, (credits.get("cast") or [])[:10], cast=True)
                save_people(cur, movie_id, (p for p in (credits.get("crew") or []) if p.get("job") == "Director"))
        time.sleep(0.25)
    logger.info("Movies with valid runtime: %s; unavailable or missing runtime: %s", loaded, skipped)


def main():
    parser = argparse.ArgumentParser(description="Load runtimes and credits from TMDB")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--min-votes", type=int, default=0)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.limit <= 10000 or args.min_votes < 0:
        parser.error("limit must be 1–10000 and min-votes nonnegative")
    logging.basicConfig(level=logging.INFO)
    with connect() as conn:
        enrich(conn, args.limit, args.refresh, args.min_votes)


if __name__ == "__main__":
    main()
