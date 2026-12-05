from datetime import date

from app.schemas import Filters, Sort

POSTER = "https://image.tmdb.org/t/p/w500"
SORTS = {
    "popular": "m.popularity DESC NULLS LAST",
    "rating": "m.vote_average DESC NULLS LAST, m.vote_count DESC NULLS LAST",
    "newest": "m.release_date DESC NULLS LAST",
    "oldest": "m.release_date ASC NULLS LAST",
    "title": "LOWER(m.title) ASC",
}
MOVIE = """
m.id, m.title, m.original_title, m.overview, m.release_date,
EXTRACT(YEAR FROM m.release_date)::int AS year, m.vote_average AS rating,
m.vote_count, m.runtime, m.tagline, m.poster_path
"""
GENRES = """
ARRAY(SELECT genre_id FROM movie_genres WHERE movie_id=m.id ORDER BY genre_id) AS genres
"""

CREDITS = """
ARRAY(SELECT person_id FROM movie_cast WHERE movie_id=m.id ORDER BY person_id) AS _actor_ids,
ARRAY(SELECT person_id FROM movie_directors WHERE movie_id=m.id ORDER BY person_id) AS _director_ids
"""


def movie_json(row):
    row = dict(row)
    path = row.pop("poster_path")
    row["poster_url"] = POSTER + path if path and path.startswith("/") else None
    return row


def find_movies(db, filters: Filters, genres: list[int], q: str | None,
                actor_id: int | None, director_id: int | None, sort: Sort, page: int, limit: int):
    where = []
    args = []
    values = (
        ("m.vote_average >= %s", filters.min_rating),
        ("m.release_date >= %s", date(filters.year_from, 1, 1) if filters.year_from else None),
        ("m.release_date <= %s", date(filters.year_to, 12, 31) if filters.year_to else None),
        ("m.runtime <= %s", filters.max_runtime),
        ("EXISTS (SELECT 1 FROM movie_genres g WHERE g.movie_id=m.id AND g.genre_id=ANY(%s))", genres or None),
        ("EXISTS (SELECT 1 FROM movie_cast c WHERE c.movie_id=m.id AND c.person_id=%s)", actor_id),
        ("EXISTS (SELECT 1 FROM movie_directors d WHERE d.movie_id=m.id AND d.person_id=%s)", director_id),
    )
    for predicate, value in values:
        if value is not None:
            where.append(predicate)
            args.append(value)
    if q and (q := q.strip()):
        escaped = q.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        where.append("(m.title ILIKE %s ESCAPE '!' OR m.original_title ILIKE %s ESCAPE '!')")
        args.extend([f"%{escaped}%"] * 2)
    clause = " AND ".join(where) if where else "TRUE"
    order = SORTS[sort]
    rows = db.execute(
        f"""SELECT {MOVIE}, {GENRES} FROM movies m WHERE {clause}
        ORDER BY {order}, m.id LIMIT %s OFFSET %s""",
        [*args, limit, (page - 1) * limit],
    ).fetchall()
    total = db.execute(f"SELECT count(*) AS total FROM movies m WHERE {clause}", args).fetchone()["total"]
    return {"items": [movie_json(row) for row in rows], "page": page, "limit": limit, "total": total}


def movie_detail(db, movie_id):
    row = db.execute(f"SELECT {MOVIE}, {GENRES} FROM movies m WHERE m.id=%s", (movie_id,)).fetchone()
    if row is None:
        return None
    movie = movie_json(row)
    movie["cast"] = db.execute(
        """SELECT p.id,p.name,p.profile_path,c.character FROM movie_cast c
        JOIN people p ON p.id=c.person_id WHERE c.movie_id=%s ORDER BY c.cast_order NULLS LAST,p.id""",
        (movie_id,),
    ).fetchall()
    movie["directors"] = db.execute(
        """SELECT p.id,p.name,p.profile_path FROM movie_directors d
        JOIN people p ON p.id=d.person_id WHERE d.movie_id=%s ORDER BY p.id""",
        (movie_id,),
    ).fetchall()
    return movie


def recommendation_candidates(db, members, mode):
    """Stream candidates without discarding any possible top-ranked result."""
    where, args = [], []
    if mode != "compromise":
        relaxed = mode == "relaxed"
        for field, column, delta, lower in (
            ("min_rating", "m.vote_average", 0.5, True),
            ("year_from", "EXTRACT(YEAR FROM m.release_date)", 5, True),
            ("year_to", "EXTRACT(YEAR FROM m.release_date)", 5, False),
            ("max_runtime", "m.runtime", 15, False),
        ):
            bounds = [member[field] for member in members if member.get(field) is not None]
            if not bounds:
                continue
            bound = float(max(bounds) if lower else min(bounds))
            if relaxed:
                bound += -delta if lower else delta
            where.append(f"{column} {'>=' if lower else '<='} %s")
            args.append(bound)
        for field, table in (("actor_id", "movie_cast"), ("director_id", "movie_directors")):
            for person_id in sorted({m[field] for m in members if m.get(field) is not None}):
                where.append(f"EXISTS (SELECT 1 FROM {table} c WHERE c.movie_id=m.id AND c.person_id=%s)")
                args.append(person_id)
    clause = " AND ".join(where) if where else "TRUE"
    # Title queries are evaluated literally with Unicode casefold in the scorer.
    # A named cursor fetches batches from PostgreSQL, including in compromise mode.
    with db.cursor(name="recommendation_candidates") as cursor:
        cursor.itersize = 256
        cursor.execute(f"SELECT {MOVIE}, {GENRES}, {CREDITS} FROM movies m WHERE {clause}", args)
        for row in cursor:
            yield movie_json(row)
