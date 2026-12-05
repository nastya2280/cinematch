from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from fastapi import HTTPException


def hash_token(token):
    return sha256(token.encode()).digest()


def create_user(db, name):
    token = token_urlsafe(32)
    user = db.execute(
        "INSERT INTO users (id,name,token_hash) VALUES (%s,%s,%s) RETURNING id AS user_id,name,created_at",
        (uuid4(), name, hash_token(token)),
    ).fetchone()
    return {**user, "token": token}


def read_preferences(db, user_id):
    return db.execute("""
        SELECT p.min_rating,p.year_from,p.year_to,p.max_runtime,p.actor_id,p.director_id,p.q,
               ARRAY(SELECT genre_id FROM preference_genres WHERE user_id=u.id ORDER BY genre_id) AS genres
        FROM users u LEFT JOIN preferences p ON p.user_id=u.id WHERE u.id=%s
        """, (user_id,)).fetchone()


def set_preferences(db, user_id, pref):
    genres = sorted(set(pref.genres))
    found = {row["id"] for row in db.execute("SELECT id FROM genres WHERE id=ANY(%s)", (genres,))}
    if set(genres) != found:
        raise HTTPException(422, {"genres_not_found": sorted(set(genres) - found)})
    for field, table in (("actor_id", "movie_cast"), ("director_id", "movie_directors")):
        person_id = getattr(pref, field)
        if person_id is not None and db.execute(
            f"SELECT 1 FROM {table} WHERE person_id=%s LIMIT 1", (person_id,)
        ).fetchone() is None:
            raise HTTPException(422, {field: "Person not found in this catalog role"})
    db.execute("""
        INSERT INTO preferences (user_id,min_rating,year_from,year_to,max_runtime,actor_id,director_id,q)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (user_id) DO UPDATE SET min_rating=EXCLUDED.min_rating,
        year_from=EXCLUDED.year_from,year_to=EXCLUDED.year_to,max_runtime=EXCLUDED.max_runtime,
        actor_id=EXCLUDED.actor_id,director_id=EXCLUDED.director_id,q=EXCLUDED.q
        """, (user_id, pref.min_rating, pref.year_from, pref.year_to, pref.max_runtime,
              pref.actor_id, pref.director_id, pref.q))
    db.execute("DELETE FROM preference_genres WHERE user_id=%s", (user_id,))
    with db.cursor() as cur:
        cur.executemany("INSERT INTO preference_genres (user_id,genre_id) VALUES (%s,%s)",
                        [(user_id, genre) for genre in genres])
    return read_preferences(db, user_id)


def get_group(db, group_id):
    group = db.execute("SELECT id AS group_id,name,created_by,created_at FROM groups WHERE id=%s",
                       (group_id,)).fetchone()
    if group is None:
        raise HTTPException(404, "Group not found")
    return group


def get_members(db, group_id):
    return db.execute("""
        SELECT u.id AS user_id,u.name,p.min_rating,p.year_from,p.year_to,p.max_runtime,p.actor_id,p.director_id,p.q,
               ARRAY(SELECT genre_id FROM preference_genres WHERE user_id=u.id ORDER BY genre_id) AS genres
        FROM group_members gm JOIN users u ON u.id=gm.user_id
        LEFT JOIN preferences p ON p.user_id=u.id
        WHERE gm.group_id=%s ORDER BY u.name,u.id
        """, (group_id,)).fetchall()


def join_group(db, group_id, user_id):
    db.execute("INSERT INTO group_members (group_id,user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",
               (group_id, user_id))


def create_group(db, user_id, name):
    group_id = uuid4()
    db.execute("INSERT INTO groups (id,name,created_by) VALUES (%s,%s,%s)", (group_id, name, user_id))
    join_group(db, group_id, user_id)
    return {**get_group(db, group_id), "members": get_members(db, group_id)}
