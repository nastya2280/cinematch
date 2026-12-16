# Семинар 14. Безопасное обновление Backend и PostgreSQL

## Compose и подключение

`compose.yaml` содержит сервис `db` на `postgres:17-alpine` и постоянный том
`pgdata:/var/lib/postgresql/data`. Сервис `app` получает `DB_HOST=db`, порт
`5432`, имя, пользователя и пароль из `.env`. Приложение запускает
`python -m app.migrate` до старта Uvicorn. Проверка выполняется только в
отдельном Compose-проекте. При обновлении нельзя использовать `docker compose
down -v`, `docker volume rm` или удалять `pgdata`.

## Backup и восстановление

Команды выполняются для тестовой базы. Рабочий том не удаляется.

```bash
docker compose exec -T db pg_dump -U "$DB_USER" -Fc "$DB_NAME" > backup.dump
docker compose exec -T db createdb -U "$DB_USER" restore_db
docker compose exec -T db pg_restore --exit-on-error -U "$DB_USER" \
  -d restore_db < backup.dump
```

Проверка результата:

```bash
docker compose exec -T db psql -XAt -U "$DB_USER" -d "$DB_NAME" \
  -f docs/seminar14/catalog.sql > before.log
docker compose exec -T db psql -XAt -U "$DB_USER" -d restore_db \
  -f docs/seminar14/catalog.sql > restored.log
cmp before.log restored.log
```

Дамп не содержит `.env`, пароли, роли и внешние изображения. Восстановление
выполняется в новую пустую БД. Сначала сохраняется дамп, затем проверяется
его содержимое, и только потом приложение подключается к восстановленной БД.

## Миграции

`app.migrate` применяет версии в порядке `001_catalog`, `002_backend`,
`003_preference_filters`. Применённые версии записываются в
`schema_migrations`, поэтому повторный запуск не выполняет SQL повторно.
Миграции блокируются транзакционным advisory lock.

```bash
docker compose exec -T app python -m app.migrate
docker compose exec -T db psql -XAt -U "$DB_USER" -d "$DB_NAME" \
  -c 'SELECT version FROM schema_migrations ORDER BY version;'
```

Проверка повторного запуска состоит в сравнении вывода `schema_migrations` до
и после второй команды. Разрушительный downgrade не выполняется. В проекте
нет автоматического rollback SQL-миграций, поэтому возврат версии приложения
делается вместе с восстановлением дампа, если новая схема несовместима.

## Проверка обновления и rollback

Перед обновлением, после миграции и после возврата образа выполняется:

```bash
docker compose exec -T db psql -XAt -U "$DB_USER" -d "$DB_NAME" \
  -f docs/seminar14/catalog.sql > catalog-state.log
```

`catalog.sql` сохраняет только число строк, MD5-отпечатки строк, одну
контрольную запись с хешем названия и число нарушенных внешних связей. В него
не попадают токены, пароли и полный каталог.

В учебной проверке использовались две версии Backend, один постоянный том,
синтетическая контрольная запись `movies.id=6314` и отдельная БД для
восстановления. Повторный запуск миграций не изменил список версий.
Результаты `before.log`, `restored.log`, `updated.log` и `rollback.log`
совпали побайтно. Все таблицы содержали по одной контрольной записи, хеши
совпали, а `orphan_genres`, `orphan_cast` и `orphan_directors` равны нулю.
Оба образа ответили на `/api/health` с HTTP 200.

Файлы с результатами находятся рядом с этой инструкцией. Проверка выполнена
на локальном Docker Compose и не затрагивала рабочий каталог данных.
