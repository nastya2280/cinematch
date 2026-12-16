"""Проверка API глазами клиента: после запуска, обновления и отката.

Запуск: python scripts/check_client.py --base-url http://127.0.0.1:8000 \
            --expect-version 0.5.0 --expect-sha <SHA коммита>

Только стандартная библиотека и только чтение: данные в БД не меняются.
Код возврата 0 — все проверки прошли, 1 — есть ошибка.
"""
import argparse
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class Skip(Exception):
    """Проверку нечем выполнить: это не успех и не ошибка."""


MOVIE_FIELDS = {"id", "title", "year", "rating", "poster_url", "genres"}


def call(base, path, method="GET", headers=None):
    request = Request(base + path, method=method, headers=headers or {})
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, response.headers, response.read()
    except HTTPError as error:
        return error.code, error.headers, error.read()


def body_of(base, path, status=200):
    code, _, raw = call(base, path)
    assert code == status, f"HTTP {code}, ожидали {status}"
    return json.loads(raw)


def health(args):
    data = body_of(args.base_url, "/api/health")
    assert data == {"status": "ok", "database": "ok"}, data
    return data


def version(args):
    data = body_of(args.base_url, "/api/version")
    assert set(data) == {"version", "commit_sha"}, data
    if args.expect_version:
        assert data["version"] == args.expect_version, f"{data}, ожидали {args.expect_version}"
    if args.expect_sha:
        assert data["commit_sha"] == args.expect_sha, f"{data}, ожидали {args.expect_sha}"
    return data


def genres(args):
    data = body_of(args.base_url, "/api/genres")
    assert isinstance(data, list) and all({"id", "name"} <= set(g) for g in data), data
    return f"жанров: {len(data)}"


def movies(args):
    data = body_of(args.base_url, "/api/movies?page=1&limit=20")
    assert {"items", "page", "limit", "total"} <= set(data), sorted(data)
    for item in data["items"]:
        assert MOVIE_FIELDS <= set(item), f"нет полей {MOVIE_FIELDS - set(item)}"
    assert data["total"] >= args.min_movies, f"фильмов {data['total']}, ожидали от {args.min_movies}"
    return f"фильмов: {data['total']}"


def card(args):
    items = body_of(args.base_url, "/api/movies?limit=1")["items"]
    if not items:
        raise Skip("каталог пуст, карточку открыть нельзя")
    data = body_of(args.base_url, f"/api/movies/{items[0]['id']}")
    assert {"cast", "directors"} <= set(data), sorted(data)
    return f"id={data['id']}"


def empty_search(args):
    data = body_of(args.base_url, "/api/movies?q=" + quote("Ыыыфильмкоторогонет"))
    assert data["items"] == [] and data["total"] == 0, data
    return "200, пустой список"


def bad_filter(args):
    data = body_of(args.base_url, "/api/movies?min_rating=15", status=422)
    assert data["error"] == "validation_error", data
    return "422 validation_error"


def cors(args):
    ask = {"Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "authorization"}
    _, headers, _ = call(args.base_url, "/api/movies", "OPTIONS", {"Origin": args.origin, **ask})
    assert headers.get("Access-Control-Allow-Origin") == args.origin, "адрес клиента не разрешён в CORS_ORIGINS"
    _, headers, _ = call(args.base_url, "/api/movies", "OPTIONS", {"Origin": "http://evil.example", **ask})
    assert headers.get("Access-Control-Allow-Origin") is None, "разрешён посторонний origin"
    return f"{args.origin} разрешён, посторонний — нет"


def main():
    parser = argparse.ArgumentParser(description="Проверка API глазами клиента")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--origin", default="http://localhost:3000", help="адрес Frontend из CORS_ORIGINS")
    parser.add_argument("--min-movies", type=int, default=0)
    parser.add_argument("--expect-version")
    parser.add_argument("--expect-sha")
    parser.add_argument("--skip-version", action="store_true", help="для образов без /api/version")
    args = parser.parse_args()
    args.base_url = args.base_url.rstrip("/")

    checks = [health, version, genres, movies, card, empty_search, bad_filter, cors]
    if args.skip_version:
        checks.remove(version)
    passed = failed = 0
    for check in checks:
        try:
            print(f"PASS {check.__name__}: {check(args)}")
            passed += 1
        except Skip as reason:
            print(f"SKIP {check.__name__}: {reason}")
        except (AssertionError, URLError, OSError, ValueError, KeyError) as error:
            failed += 1
            print(f"FAIL {check.__name__}: {error}")
    print(f"Итог: прошло {passed}, ошибок {failed}, пропущено {len(checks) - passed - failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
