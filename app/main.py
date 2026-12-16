import logging
import os
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import accounts, catalog
from app.db import connection
from app.schemas import (
    CreateGroup, CreateUser, DbId, Filters, Genre, Group, JoinGroup, Mode, MovieDetail,
    MoviePage, NewUser, Preferences, Recommendation, SavedPreferences, Sort,
)
from app.scoring import rank_movies
from app.settings import Settings

logger = logging.getLogger(__name__)
router = APIRouter()
bearer = HTTPBearer(auto_error=False)


# scope="function" в Depends: транзакция фиксируется до отправки ответа, а не после.
def database(request: Request):
    with connection(request.app.state.settings) as db:
        yield db


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(database, scope="function")):
    if credentials is not None and 1 <= len(credentials.credentials) <= 128:
        user = db.execute("SELECT id FROM users WHERE token_hash=%s",
                          (accounts.hash_token(credentials.credentials),)).fetchone()
        if user is not None:
            return user["id"]
    raise HTTPException(401, "A valid user token is required", headers={"WWW-Authenticate": "Bearer"})


def catalog_filters(min_rating: float | None = Query(None, ge=0, le=10),
                    year_from: int | None = Query(None, ge=1900),
                    year_to: int | None = Query(None, ge=1900),
                    max_runtime: int | None = Query(None, gt=0, le=1440)):
    try:
        return Filters(min_rating=min_rating, year_from=year_from, year_to=year_to, max_runtime=max_runtime)
    except ValueError as exc:
        raise HTTPException(422, "Years must be in order and may not exceed the current year") from exc


@router.get("/health")
def health(db=Depends(database, scope="function")):
    db.execute("SELECT 1").fetchone()
    return {"status": "ok", "database": "ok"}

@router.get("/version")
def version():
    return {
        "version": os.getenv("CINEMATCH_VERSION", "unknown"),
        "commit_sha": os.getenv("CINEMATCH_COMMIT_SHA", "unknown"),
    }
@router.get("/genres", response_model=list[Genre])
def genres(db=Depends(database, scope="function")):
    return db.execute("SELECT id,name FROM genres ORDER BY name,id").fetchall()


@router.get("/movies", response_model=MoviePage)
def movies(filters: Filters = Depends(catalog_filters), genres: list[str] | None = Query(None),
           q: str | None = Query(None, max_length=120), actor_id: DbId | None = None,
           director_id: DbId | None = None, sort: Sort = "popular",
           page: int = Query(1, ge=1, le=10000), limit: int = Query(20, ge=1, le=100),
           db=Depends(database, scope="function")):
    try:
        raw = [part.strip() for value in (genres or []) for part in value.split(",")]
        if len(raw) > 30 or any(not item.isascii() or not item.isdigit() or len(item) > 10 for item in raw):
            raise ValueError
        ids = sorted({int(item) for item in raw})
        if any(not 1 <= genre <= 2147483647 for genre in ids):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(422, "genres must contain up to 30 positive integer IDs") from exc
    if q is not None and chr(0) in q:
        raise HTTPException(422, "q must not contain a null character")
    return catalog.find_movies(db, filters, ids, q, actor_id, director_id, sort, page, limit)


@router.get("/movies/{movie_id}", response_model=MovieDetail)
def movie(movie_id: DbId, db=Depends(database, scope="function")):
    result = catalog.movie_detail(db, movie_id)
    if result is None:
        raise HTTPException(404, "Movie not found")
    return result


@router.post("/users", status_code=201, response_model=NewUser)
def create_user(body: CreateUser, db=Depends(database, scope="function")):
    return accounts.create_user(db, body.name)


def require_self(requested, caller):
    if requested is not None and requested != caller:
        raise HTTPException(403, "This operation is restricted to your own profile")


@router.get("/users/{user_id}/preferences", response_model=SavedPreferences)
def preferences(user_id: UUID, caller=Depends(current_user), db=Depends(database, scope="function")):
    require_self(user_id, caller)
    return accounts.read_preferences(db, caller)


@router.put("/users/{user_id}/preferences", response_model=SavedPreferences)
def set_preferences(user_id: UUID, body: Preferences, caller=Depends(current_user), db=Depends(database, scope="function")):
    require_self(user_id, caller)
    return accounts.set_preferences(db, caller, body)


@router.post("/groups", status_code=201, response_model=Group)
def create_group(body: CreateGroup, caller=Depends(current_user), db=Depends(database, scope="function")):
    require_self(body.created_by, caller)
    return accounts.create_group(db, caller, body.name)


@router.post("/groups/{group_id}/members", response_model=Group)
def join_group(group_id: UUID, body: JoinGroup | None = None, caller=Depends(current_user), db=Depends(database, scope="function")):
    require_self(body.user_id if body else None, caller)
    group = accounts.get_group(db, group_id)
    accounts.join_group(db, group_id, caller)
    return {**group, "members": accounts.get_members(db, group_id)}


def group_for_member(db, group_id, caller):
    group = accounts.get_group(db, group_id)
    if db.execute("SELECT 1 FROM group_members WHERE group_id=%s AND user_id=%s",
                  (group_id, caller)).fetchone() is None:
        raise HTTPException(403, "Join the group first")
    return group


@router.get("/groups/{group_id}", response_model=Group)
def group(group_id: UUID, caller=Depends(current_user), db=Depends(database, scope="function")):
    return {**group_for_member(db, group_id, caller), "members": accounts.get_members(db, group_id)}


@router.get("/groups/{group_id}/recommendations", response_model=list[Recommendation])
def recommendations(group_id: UUID, mode: Mode = "strict", limit: int = Query(20, ge=1, le=100),
                    caller=Depends(current_user), db=Depends(database, scope="function")):
    group_for_member(db, group_id, caller)
    members = accounts.get_members(db, group_id)
    candidates = catalog.recommendation_candidates(db, members, mode)
    try:
        return rank_movies(candidates, members, limit=limit, mode=mode)
    finally:
        candidates.close()


def create_app(settings: Settings | None = None):
    app = FastAPI(title="CineMatch API", version="1.0.0")
    app.state.settings = settings or Settings.from_env()
    app.add_middleware(CORSMiddleware, allow_origins=list(app.state.settings.cors_origins),
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["Authorization", "Content-Type"])

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request, exc):
        return JSONResponse(status_code=exc.status_code, headers=exc.headers,
                            content={"error": "http_error", "details": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        details = [{"location": list(e["loc"]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"error": "validation_error", "details": details})

    @app.exception_handler(psycopg.Error)
    async def database_error(request, exc):
        unavailable = isinstance(exc, (psycopg.OperationalError, psycopg.InterfaceError))
        logger.error("Database failure in %s (%s)", request.url.path, type(exc).__name__)
        return JSONResponse(status_code=503 if unavailable else 500,
                            content={"error": "database_unavailable" if unavailable else "database_error",
                                     "details": "Database operation did not complete"})

    app.include_router(router, prefix="/api")
    app.include_router(router, include_in_schema=False)
    return app


app = create_app()
