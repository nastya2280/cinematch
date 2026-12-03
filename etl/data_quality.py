"""Validation of TMDB movie payloads. No network or database side effects."""
from datetime import date
import math

TEXT_FIELDS = ('title', 'original_title', 'overview', 'original_language', 'poster_path', 'backdrop_path')


def validate_movie(raw, genre_ids):
    if not isinstance(raw, dict):
        raise ValueError('movie must be an object')
    movie = dict(raw)
    if type(movie.get('id')) is not int or movie['id'] <= 0:
        raise ValueError('id must be a positive integer')
    for key in TEXT_FIELDS:
        value = movie.get(key)
        if value is not None and not isinstance(value, str):
            raise ValueError(f'{key} must be a string or null')
        movie[key] = value.strip() or None if isinstance(value, str) else None
    if movie['title'] is None:
        raise ValueError('title is required and must not be blank')
    value = movie.get('release_date')
    if value in ('', None):
        movie['release_date'] = None
    else:
        if not isinstance(value, str) or len(value) != 10:
            raise ValueError('release_date must use YYYY-MM-DD')
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError('release_date is not a calendar date') from exc
        if parsed.isoformat() != value:
            raise ValueError('release_date must use YYYY-MM-DD')
    for key in ('vote_average', 'popularity', 'vote_count'):
        value = movie.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or (isinstance(value, float) and not math.isfinite(value)):
            raise ValueError(f'{key} must be a finite number')
        if value < 0 or (key == 'vote_average' and value > 10):
            raise ValueError(f'{key} is outside allowed range')
        if key == 'vote_count' and (type(value) is not int or value > 2147483647):
            raise ValueError('vote_count must fit a nonnegative PostgreSQL integer')
    if movie['id'] > 2147483647:
        raise ValueError('id exceeds PostgreSQL integer range')
    genres = movie.get('genre_ids', [])
    if not isinstance(genres, list) or any(type(g) is not int or g not in genre_ids for g in genres):
        raise ValueError('genre_ids must contain known integer identifiers')
    movie['genre_ids'] = list(dict.fromkeys(genres))
    return movie


def save_movie(cur, movie):
    fields = ('id',) + TEXT_FIELDS[:3] + ('release_date', 'original_language', 'vote_average', 'vote_count', 'popularity', 'poster_path', 'backdrop_path')
    columns = ', '.join(fields)
    updates = ', '.join(f'{f} = EXCLUDED.{f}' for f in fields if f != 'id')
    cur.execute(f'INSERT INTO movies ({columns}) VALUES ({", ".join(["%s"] * len(fields))}) ON CONFLICT (id) DO UPDATE SET {updates}, updated_at = now()', [movie.get(f) for f in fields])
    cur.execute('DELETE FROM movie_genres WHERE movie_id = %s', (movie['id'],))
    for genre in movie['genre_ids']:
        cur.execute('INSERT INTO movie_genres (movie_id, genre_id) VALUES (%s, %s)', (movie['id'], genre))


def ingest_movies(conn, records, genre_ids, logger):
    """One transaction per movie; invalid records do not abort the batch."""
    accepted = rejected = 0
    for raw in records:
        try:
            movie = validate_movie(raw, genre_ids)
        except ValueError as exc:
            rejected += 1
            logger.warning('movie_id=%s rejected: %s', raw.get('id') if isinstance(raw, dict) else None, exc)
            continue
        # SQL/connection errors are operational failures and must remain visible.
        try:
            with conn.cursor() as cur:
                save_movie(cur, movie)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        accepted += 1
    return {'accepted': accepted, 'rejected': rejected}


class BatchValidationError(ValueError):
    """The complete page is rejected before any database operation."""


def ingest_page(conn, payload, genre_ids, logger):
    """Validate the entire TMDB page, then save it in one transaction.

    Call with a dedicated connection without an existing transaction.
    Other callers may continue using ingest_movies for per-record imports.
    """
    movies = validate_page(payload, genre_ids, logger)
    try:
        with conn.cursor() as cur:
            for movie in movies:
                save_movie(cur, movie)
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception('TMDB page database error; page transaction rolled back')
        raise
    logger.info('TMDB page imported: accepted=%s rejected=0', len(movies))
    return {'accepted': len(movies), 'rejected': 0}


def validate_page(payload, genre_ids, logger):
    """Pure preflight: validate shape, records and unique IDs within a page."""
    if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
        message = 'TMDB page rejected: results must be an array; no data written'
        logger.error(message)
        raise BatchValidationError(message)
    movies = []
    seen = set()
    for index, raw in enumerate(payload['results']):
        try:
            movie = validate_movie(raw, genre_ids)
            if movie['id'] in seen:
                raise ValueError(f"duplicate id {movie['id']} in page")
            seen.add(movie['id'])
            movies.append(movie)
        except ValueError as exc:
            movie_id = raw.get('id') if isinstance(raw, dict) else None
            message = (f'TMDB page rejected: results[{index}], movie_id={movie_id}: '
                       f'{exc}; no data written')
            logger.error(message)
            raise BatchValidationError(message) from exc
    return movies
