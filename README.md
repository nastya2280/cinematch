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
docker compose exec app python -m etl.load_movies --pages 5
docker compose exec app python -m etl.enrich_movies --limit 100
curl -fsS 'http://localhost:8000/api/movies?min_rating=7&limit=3'
```

Используйте обычный `docker compose down`, чтобы остановить сервисы. Команда с `-v` удаляет локальный том PostgreSQL. Не публикуйте `.env`, токены, пароли и дампы баз.

## Что лежит в репозитории

- `app/` — API, модели запросов, каталог, операции с группами и формула подбора.
- `etl/` — импорт, обогащение и валидация данных.
- `schema.sql`, `enrich.sql`, `migrations/` — схема PostgreSQL и история миграций.
- `tests/` — тесты подбора, ETL и цепочки API → PostgreSQL; `coursework/seminar*/` — материалы отдельных учебных этапов, не рантайм приложения.
- `docs/backend.md` — запуск без Docker, API, БД, алгоритм, тесты и порядок работы в команде.

Данные о фильмах и постеры предоставляет [TMDB](https://www.themoviedb.org/). Проект использует API TMDB, но не одобрен и не сертифицирован TMDB. База каталога и учётные данные не входят в репозиторий.

## Режимы подбора

`strict` соблюдает исходные ограничения всех участников. Прежнее поведение с допустимым ослаблением доступно явно как `mode=relaxed`; `compromise` ранжирует по числу участников с выполненными ограничениями. Клиентам, ожидающим старое поведение strict, нужно передавать `mode=relaxed`.

Скрипты импорта запускаются как модули: `python -m etl.load_movies` и `python -m etl.enrich_movies`. Учебные этапы сохранены в [coursework/](coursework/README.md).
