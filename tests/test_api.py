import os
from time import perf_counter

import pytest
from fastapi.testclient import TestClient

from app.db import connection
from app.main import create_app
from app.migrate import migrate
from app.settings import Settings


@pytest.fixture(scope="module")
def api():
    dsn = os.getenv("CINEMATCH_TEST_DSN")
    if not dsn:
        pytest.skip("Set CINEMATCH_TEST_DSN to an empty dedicated cinematch_test database")
    settings = Settings(database_url=dsn)
    with connection(settings) as db:
        target = db.execute("SELECT current_database() AS name, to_regclass('movies') AS movies").fetchone()
        assert target == {"name": "cinematch_test", "movies": None}, "Use a fresh dedicated database named cinematch_test"
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", dsn)
        import importlib
        migration_module = importlib.import_module("app.migrate")
        with pytest.MonkeyPatch.context() as legacy:
            legacy.setattr(migration_module, "MIGRATIONS", migration_module.MIGRATIONS[:2])
            migrate()
        # Upgrade an existing profile, not only an empty installation.
        from app.accounts import create_user
        with connection(settings) as db:
            old_user = create_user(db, "Migration probe")["user_id"]
            db.execute("INSERT INTO preferences(user_id,min_rating) VALUES (%s,7)", (old_user,))
        migrate()
        migrate()
        with connection(settings) as db:
            saved = db.execute("SELECT min_rating,actor_id,director_id,q FROM preferences WHERE user_id=%s", (old_user,)).fetchone()
            assert saved["min_rating"] == 7
            assert saved["actor_id"] is saved["director_id"] is saved["q"] is None
            db.execute("DELETE FROM users WHERE id=%s", (old_user,))
    with connection(settings) as db:
        db.execute("INSERT INTO genres(id,name) VALUES (35,'Комедия'),(878,'Фантастика')")
        db.execute("""
            INSERT INTO movies(id,title,original_title,release_date,vote_average,runtime,popularity,poster_path)
            VALUES (1,'Комедия 100%','Funny','2015-01-01',8,110,20,'/one.jpg'),
            (2,'Фантастика','Science Fiction','1990-01-01',7,130,10,NULL),
            (3,'Кино для всех','Everyone','2020-05-01',8.5,105,30,'/three.jpg')
            """)
        db.execute("INSERT INTO movie_genres(movie_id,genre_id) VALUES (1,35),(2,878),(3,35),(3,878)")
        db.execute("INSERT INTO people(id,name) VALUES (10,'Актёр'),(11,'Режиссёр')")
        db.execute("INSERT INTO movie_cast(movie_id,person_id,cast_order) VALUES (1,10,0)")
        db.execute("INSERT INTO movie_directors(movie_id,person_id) VALUES (1,11)")
    with TestClient(create_app(settings)) as client:
        yield client, settings


def register(client, name):
    response = client.post("/api/users", json={"name": name})
    assert response.status_code == 201, response.text
    user = response.json()
    return user["user_id"], {"Authorization": f"Bearer {user['token']}"}


def test_canonical_health_reports_database_readiness(api):
    client, _ = api
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_catalog_combinations_and_pagination(api):
    client, _ = api
    assert client.get("/health").json()["database"] == "ok"
    assert len(client.get("/api/genres").json()) == 2
    response = client.get("/api/movies?genres=35,878&year_from=2000&min_rating=8&max_runtime=115&sort=rating&limit=1")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["total"] == 2 and result["items"][0]["id"] == 3
    assert client.get("/api/movies?sort=rating&page=2&limit=1").json()["items"][0]["id"] == 1
    assert client.get("/api/movies?q=Science").json()["items"][0]["id"] == 2
    assert client.get("/api/movies", params={"q": "%"}).json()["total"] == 1
    assert client.get("/api/movies?actor_id=10&director_id=11").json()["total"] == 1
    detail = client.get("/api/movies/1").json()
    assert detail["cast"][0]["id"] == 10 and detail["directors"][0]["id"] == 11
    assert detail["poster_url"].endswith("/one.jpg")
    assert client.get("/api/movies/999").status_code == 404


@pytest.mark.parametrize("query", ["min_rating=11", "year_from=2020&year_to=2000", "genres=x", "limit=101", "q=%00"])
def test_invalid_filters(api, query):
    client, _ = api
    response = client.get(f"/api/movies?{query}")
    assert response.status_code == 422, response.text
    assert "error" in response.json()


def test_preferences_access_and_group_recommendations(api):
    client, _ = api
    first, first_token = register(client, "Аня")
    second, second_token = register(client, "Иван")
    path = f"/api/users/{first}/preferences"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=second_token).status_code == 403
    assert client.get(path, headers=first_token).json()["genres"] == []
    assert client.put(path, headers=first_token, json={"genres": [999]}).status_code == 422
    assert client.put(path, headers=first_token, json={"genres": [35, 35], "min_rating": 8}).json()["genres"] == [35]
    response = client.put(f"/api/users/{second}/preferences", headers=second_token,
                          json={"genres": [878], "max_runtime": 120})
    assert response.status_code == 200, response.text
    group = client.post("/api/groups", headers=first_token, json={"name": "Пятница"})
    assert group.status_code == 201, group.text
    url = f"/api/groups/{group.json()['group_id']}"
    assert client.get(url, headers=second_token).status_code == 403
    for _ in range(2):
        joined = client.post(f"{url}/members", headers=second_token)
        assert len(joined.json()["members"]) == 2
    result = client.get(f"{url}/recommendations", headers=first_token)
    assert result.status_code == 200, result.text
    assert result.json()[0]["movie"]["id"] == 3
    assert result.json()[0]["group_score"] == 1
    assert {match["user_id"] for match in result.json()[0]["match_per_user"]} == {first, second}


def test_recommendations_on_five_thousand_movies(api):
    client, settings = api
    with connection(settings) as db:
        db.execute("""
            INSERT INTO movies(id,title,release_date,vote_average,runtime,vote_count,overview)
            SELECT n, 'Movie ' || n, '2015-01-01'::date, 8, 110, 150, repeat('Plot ', 24)
            FROM generate_series(10000, 14999) n
            """)
        db.execute("INSERT INTO movie_genres SELECT n,35 FROM generate_series(10000,14999) n")
    try:
        _, token = register(client, "Хост")
        group = client.post("/api/groups", headers=token, json={"name": "5 участников"}).json()["group_id"]
        for n in range(4):
            user, member_token = register(client, f"Участник {n}")
            assert client.put(f"/api/users/{user}/preferences", headers=member_token,
                              json={"genres": [35], "min_rating": 7, "max_runtime": 125}).status_code == 200
            assert client.post(f"/api/groups/{group}/members", headers=member_token).status_code == 200
        started = perf_counter()
        response = client.get(f"/api/groups/{group}/recommendations", headers=token)
        elapsed = perf_counter() - started
        assert response.status_code == 200
        assert len(response.json()) == 20
        print(f"recommendations, 5003 films, 5 members: {elapsed:.3f}s")
    finally:
        with connection(settings) as db:
            db.execute("DELETE FROM movies WHERE id BETWEEN 10000 AND 14999")


def test_openapi_contains_typed_catalog_and_bearer_scheme(api):
    client, _ = api
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    response = schema["paths"]["/api/movies"]["get"]["responses"]["200"]
    assert response["content"]["application/json"]["schema"]["$ref"].endswith("/MoviePage")
    assert "/movies" not in schema["paths"]


def test_health_returns_503_without_database():
    with TestClient(create_app(Settings(database_url="host=/nonexistent-cinematch-socket dbname=cinematch_test"))) as client:
        response = client.get("/api/health")
        assert response.status_code == 503
        assert response.json()["error"] == "database_unavailable"


@pytest.mark.parametrize("mode", ["strict", "relaxed", "compromise"])
def test_sql_candidate_filter_preserves_ranking(api, mode):
    from app.catalog import MOVIE, GENRES, movie_json, recommendation_candidates
    from app.scoring import rank_movies

    _, settings = api
    members = [
        {"user_id": 1, "genres": [35], "min_rating": 8, "year_from": 2010, "max_runtime": 105},
        {"user_id": 2, "genres": [878], "year_to": 2018},
    ]
    with connection(settings) as db:
        all_movies = [movie_json(row) for row in db.execute(f"SELECT {MOVIE}, {GENRES} FROM movies m")]
        expected = rank_movies(all_movies, members, mode=mode)
        actual = rank_movies(recommendation_candidates(db, members, mode), members, mode=mode)
    assert actual == expected


def test_etl_load_and_enrich_with_psycopg3(api, monkeypatch):
    from etl import load_movies, enrich_movies
    from psycopg.rows import tuple_row

    _, settings = api
    ids = [1900000000, 1900000001]
    def payload(path, **params):
        if path == "/genre/movie/list":
            return {"genres": [{"id": 35, "name": "Комедия"}]}
        return {"total_pages": 1, "results": [
            {"id": id, "title": "ETL test", "genre_ids": [35], "vote_average": 8, "vote_count": 99999}
            for id in ids
        ]}
    monkeypatch.setattr(load_movies, "tmdb_get", payload)
    monkeypatch.setattr(load_movies.time, "sleep", lambda _: None)
    monkeypatch.setattr(enrich_movies, "tmdb_get", lambda *a, **k: {"runtime": 99, "credits": {}})
    try:
        with connection(settings) as db:
            # ETL connections use tuple rows, unlike the API connection factory.
            db.row_factory = tuple_row
            load_movies.load(db, 1, 1)
            enrich_movies.enrich(db, 2, False, 99999)
            assert not db.closed
            rows = db.execute("SELECT runtime FROM movies WHERE id = ANY(%s) ORDER BY id", (ids,)).fetchall()
            assert rows == [(99,), (99,)]
    finally:
        with connection(settings) as db:
            db.execute("DELETE FROM movies WHERE id = ANY(%s)", (ids,))


def test_extended_group_preferences_roundtrip_validation_and_modes(api):
    client, _ = api
    user, token = register(client, "Расширенные фильтры")
    path = f"/api/users/{user}/preferences"
    assert client.get(path, headers=token).json()["actor_id"] is None
    preferences = {"actor_id": 10, "director_id": 11, "q": "  FUNNY  ", "min_rating": 8}
    saved = client.put(path, headers=token, json=preferences)
    assert saved.status_code == 200, saved.text
    assert saved.json()["q"] == "FUNNY"
    assert client.get(path, headers=token).json() == saved.json()
    for invalid in ({"actor_id": 11}, {"director_id": 10}, {"actor_id": 999},
                    {"actor_id": 0}, {"director_id": -1}, {"q": "x" * 121}, {"q": "a\x00b"}):
        assert client.put(path, headers=token, json=invalid).status_code == 422
        assert client.get(path, headers=token).json() == saved.json()
    group = client.post("/api/groups", headers=token, json={"name": "Все фильтры"}).json()
    assert group["members"][0]["actor_id"] == 10
    url = f"/api/groups/{group['group_id']}"
    for mode in ("strict", "relaxed"):
        response = client.get(url + "/recommendations", headers=token, params={"mode": mode})
        assert response.status_code == 200, response.text
        assert [r["movie"]["id"] for r in response.json()] == [1]
        assert response.json()[0]["match_per_user"][0]["meets_constraints"]
    rows = client.get(url + "/recommendations?mode=compromise", headers=token).json()
    assert rows[0]["movie"]["id"] == 1
    assert any(not r["match_per_user"][0]["meets_constraints"] for r in rows)
    for query, expected in (("100%", [1]), ("100_", []), ("does not exist", [])):
        assert client.put(path, headers=token, json={"q": query}).status_code == 200
        rows = client.get(url + "/recommendations", headers=token).json()
        assert [r["movie"]["id"] for r in rows] == expected
    reset = client.put(path, headers=token, json={"genres": []}).json()
    assert reset["actor_id"] is reset["director_id"] is reset["q"] is None


@pytest.mark.parametrize("mode", ["strict", "relaxed", "compromise"])
def test_people_sql_filter_preserves_full_catalog_results(api, mode):
    from app.catalog import MOVIE, GENRES, CREDITS, movie_json, recommendation_candidates
    from app.scoring import rank_movies

    _, settings = api
    # Includes conflicting roles and queries that only match the original title.
    members = [{"user_id": 1, "actor_id": 10, "q": "FUNNY"},
               {"user_id": 2, "director_id": 11, "min_rating": 8}]
    with connection(settings) as db:
        all_movies = [movie_json(row) for row in db.execute(f"SELECT {MOVIE}, {GENRES}, {CREDITS} FROM movies m")]
        assert rank_movies(recommendation_candidates(db, members, mode), members, mode=mode) == rank_movies(all_movies, members, mode=mode)
def test_version_returns_build_metadata(monkeypatch):
    monkeypatch.setenv("CINEMATCH_VERSION", "0.5.0-test")
    monkeypatch.setenv("CINEMATCH_COMMIT_SHA", "test-sha-123")

    settings = Settings(
        database_url="host=/nonexistent-cinematch-socket dbname=cinematch_test"
    )
    with TestClient(create_app(settings)) as client:
        response = client.get("/api/version")

    assert response.status_code == 200
    assert response.json() == {
        "version": "0.5.0-test",
        "commit_sha": "test-sha-123",
    }
