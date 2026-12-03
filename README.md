# CineMatch

CineMatch ищет фильмы по локальному каталогу TMDB и подбирает варианты для группы с учётом вкусов участников. Бэкенд: FastAPI, PostgreSQL и Python. Интерфейс и каталог разделены: клиент обращается к REST API, а API не зависит от доступности TMDB во время поиска.

## Быстрый старт

Нужны Docker с Compose и свободный локальный порт 8000.

```bash
cp .env.example .env
# Задайте DB_PASSWORD в .env. Для импорта укажите также TMDB_TOKEN.
docker compose up --build -d
curl -fsS http://localhost:8000/api/health
```

[Swagger UI](http://localhost:8000/docs) · [OpenAPI](http://localhost:8000/openapi.json) · [документация бэкенда](docs/backend.md)

Миграции применяются автоматически. На чистом запуске каталог пуст до импорта. Для быстрого прогона:

```bash
docker compose exec app python load_movies.py --pages 5
docker compose exec app python enrich_movies.py --limit 100
curl -fsS 'http://localhost:8000/api/movies?min_rating=7&limit=3'
```

Используйте обычный `docker compose down`, чтобы остановить сервисы. Команда с `-v` удаляет локальный том PostgreSQL. Не публикуйте `.env`, токены, пароли и дампы баз.

## Что лежит в репозитории

- `app/` — API, модели запросов, каталог, операции с группами и формула подбора.
- `etl/`, `load_movies.py`, `enrich_movies.py`, `data_quality.py` — импорт, обогащение и валидация данных.
- `schema.sql`, `enrich.sql`, `migrations/` — схема PostgreSQL и история миграций.
- `tests/` — тесты подбора, ETL и цепочки API → PostgreSQL; `seminar*/` — материалы отдельных учебных этапов, не рантайм приложения.
- `docs/backend.md` — запуск без Docker, API, БД, алгоритм, тесты и порядок работы в команде.

Данные о фильмах и постеры предоставляет [TMDB](https://www.themoviedb.org/). Проект использует API TMDB, но не одобрен и не сертифицирован TMDB. База каталога и учётные данные не входят в репозиторий.
