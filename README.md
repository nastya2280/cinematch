# Cinematch

Cinematch ищет фильмы по локальному каталогу TMDB и подбирает варианты для группы с учётом вкусов участников. Бэкенд: FastAPI, PostgreSQL и Python. Интерфейс и каталог разделены: клиент обращается к REST API, а API не зависит от доступности TMDB во время поиска.

## Что лежит в репозитории

- `app/` — API, модели запросов, каталог, операции с группами и формула подбора.
- `frontend/` — интерфейс: каталог, профиль, личная и групповая подборки.
- `etl/` — импорт, обогащение и валидация данных.
- `schema.sql`, `enrich.sql`, `migrations/` — схема PostgreSQL и история миграций.
- `tests/` — тесты подбора, ETL и цепочки API → PostgreSQL; `coursework/seminar*/` — материалы отдельных учебных этапов
- `docs/backend.md` — запуск без Docker, API, БД, алгоритм, тесты и порядок работы в команде.

## Запуск из чистого клона

Нужны Git и Docker с Compose. Python на компьютере нужен только для проверки клиента.

```bash
git clone https://github.com/nastya2280/cinematch.git
cd cinematch
cp .env.example .env          # затем укажите в .env свой DB_PASSWORD
docker compose up --build --detach --wait
python scripts/check_client.py --base-url http://127.0.0.1:8000   # на macOS и Linux может быть python3
```

Интерфейс открывается на <http://localhost:3000>, подробности в [docs/frontend.md](docs/frontend.md). API отвечает на `http://127.0.0.1:8000/api`, Swagger — на `/docs`. Сразу после запуска каталог пуст: данные загружает ETL, для него нужен `TMDB_TOKEN`. Остановка: `docker compose stop`. Команда `down -v` удаляет том с базой, для обычной остановки она не нужна.

Если нужен другой клиент, ему понадобятся адрес API и свой origin в `CORS_ORIGINS`; подробности и проверка безопасности — в [docs/security.md](docs/security.md).

Данные о фильмах и постеры предоставляет [TMDB](https://www.themoviedb.org/). 
