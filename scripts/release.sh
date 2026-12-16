#!/usr/bin/env bash
# Обновление и откат тестового стенда по digest образа.
#
#   bash scripts/release.sh deploy ghcr.io/nastya2280/cinematch@sha256:...
#   bash scripts/release.sh rollback      вернуться на предыдущий образ
#   bash scripts/release.sh status        что развёрнуто сейчас и что было до этого
#   bash scripts/release.sh seed          загрузить учебный каталог в пустую БД
#
# Том с данными не удаляется, SQL-миграции назад не откатываются.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1   # Git Bash на Windows

PROJECT="${CINEMATCH_PROJECT:-cinematch-test}"
BASE_URL="${CINEMATCH_BASE_URL:-http://127.0.0.1:8000}"
STATE=.deploy
LOGS=reports/delivery
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$STATE" "$LOGS" backups

say() { echo "[$(date +%H:%M:%S)] $*"; }
die() { say "ОШИБКА: $*"; exit 1; }
saved() { cat "$STATE/$1" 2>/dev/null || true; }

PYTHON=""
for candidate in python3 python; do
  if "$candidate" -c '' >/dev/null 2>&1; then PYTHON="$candidate"; break; fi
done
[ -n "$PYTHON" ] || die "для проверки клиента нужен Python 3"

compose() {
  APP_IMAGE="${APP_IMAGE:-$(saved current)}" \
    docker compose -p "$PROJECT" -f compose.yaml -f compose.deploy.yaml "$@"
}
in_db() { compose exec -T db sh -c "$1"; }
query() { in_db "psql -XAt -v ON_ERROR_STOP=1 -U \"\$POSTGRES_USER\" -d ${1:-\"\$POSTGRES_DB\"}"; }
label() { docker image inspect -f "{{index .Config.Labels \"org.opencontainers.image.$2\"}}" "$1" 2>/dev/null || true; }
has_catalog() { [ "$(echo "SELECT to_regclass('movies') IS NOT NULL" | query | tr -d '\r')" = t ]; }
catalog_state() { query "${1:-}" < docs/seminar14/catalog.sql | tr -d '\r'; }

start_db() {
  compose up --detach --wait --wait-timeout 120 db >/dev/null 2>&1 || die "PostgreSQL не запустился"
}

backup() {   # дамп считается годным, только если он восстановился и данные совпали
  local dump="backups/$STAMP.dump" result=0
  in_db 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$dump"
  in_db 'dropdb --if-exists -U "$POSTGRES_USER" restore_check && createdb -U "$POSTGRES_USER" restore_check' 2>/dev/null
  in_db 'pg_restore --exit-on-error -U "$POSTGRES_USER" -d restore_check' < "$dump" || result=1
  [ "$result" -eq 0 ] && { diff <(catalog_state) <(catalog_state restore_check) >/dev/null || result=1; }
  in_db 'dropdb --if-exists -U "$POSTGRES_USER" restore_check'
  [ "$result" -eq 0 ] || die "резервная копия $dump не прошла проверку восстановлением, обновление отменено"
  say "резервная копия $dump создана и проверена восстановлением"
}

schema_guard() {   # образ должен знать все миграции, которые уже применены в БД
  local known applied ahead
  known="$(docker run --rm --entrypoint python "$1" -c \
    'from app.migrate import MIGRATIONS; print("\n".join(m[0] for m in MIGRATIONS))' | tr -d '\r' | sort)"
  applied="$(echo 'SELECT version FROM schema_migrations' | query | tr -d '\r' | sort)"
  ahead="$(comm -13 <(echo "$known") <(echo "$applied"))"
  [ -z "$ahead" ] && return 0
  say "в БД есть миграции новее образа: $(echo $ahead)"
  [ "${ALLOW_NEWER_SCHEMA:-0}" = 1 ] ||
    die "нужна проверка совместимости; после неё повторите с ALLOW_NEWER_SCHEMA=1"
}

start_app() {   # start_app <образ>: ждёт healthcheck и проверяет API
  local image="$1" version sha expect=()
  APP_IMAGE="$image" compose up --detach --no-build --wait --wait-timeout 120 app >/dev/null 2>&1 || {
    APP_IMAGE="$image" compose logs --tail 20 app || true
    return 1
  }
  say "контейнер app: $(docker inspect -f '{{.State.Health.Status}}' "$(APP_IMAGE="$image" compose ps -q app)")"
  version="$(label "$image" version)"; sha="$(label "$image" revision)"
  if [ -n "$version" ]; then expect=(--expect-version "$version" --expect-sha "$sha"); else expect=(--skip-version); fi
  "$PYTHON" scripts/check_client.py --base-url "$BASE_URL" "${expect[@]}"
}

switch_to() {   # switch_to <образ>: общая часть обновления и отката
  local image="$1" current before="" after
  current="$(saved current)"
  say "образ: $image"
  say "версия: $(label "$image" version), коммит: $(label "$image" revision)"
  APP_IMAGE="$image"; export APP_IMAGE
  start_db
  if has_catalog; then
    schema_guard "$image"
    before="$(catalog_state)"; echo "$before" > "$LOGS/$STAMP-catalog-before.log"
    backup
  fi
  if ! start_app "$image"; then
    say "новая версия не прошла проверку"
    if [ -n "$current" ] && [ "$current" != "$image" ]; then
      say "возвращаем работавший образ $current"
      start_app "$current" || die "предыдущий образ тоже не запустился, нужен разбор вручную"
      say "стенд возвращён на прежнюю версию"
    fi
    exit 1
  fi
  if [ -n "$before" ]; then
    after="$(catalog_state)"; echo "$after" > "$LOGS/$STAMP-catalog-after.log"
    if ! diff <(echo "$before") <(echo "$after"); then die "каталог изменился при смене версии"; fi
    say "каталог не изменился: $(echo "$after" | grep -m1 '^movies' | cut -d'|' -f1,2 | tr '|' ' '), отпечатки совпали"
  fi
  if [ "$current" != "$image" ]; then echo "$current" > "$STATE/previous"; echo "$image" > "$STATE/current"; fi
}

main() {
  case "${1:-}" in
    deploy)
      [[ "${2:-}" =~ @sha256:[0-9a-f]{64}$ ]] || die "нужен образ с digest (@sha256:...), а не тег"
      docker pull --quiet "$2" >/dev/null || die "образ не скачался из реестра"
      say "ОБНОВЛЕНИЕ"; switch_to "$2"; say "ГОТОВО: обновление завершено" ;;
    rollback)
      local previous; previous="$(saved previous)"
      [ -n "$previous" ] || die "предыдущий образ неизвестен, откатываться не на что"
      docker pull --quiet "$previous" >/dev/null || die "предыдущий образ не скачался из реестра"
      say "ОТКАТ"; switch_to "$previous"; say "ГОТОВО: откат завершён" ;;
    status) echo "сейчас:     $(saved current)"; echo "предыдущий: $(saved previous)" ;;
    seed) query < tests/fixtures/delivery_seed.sql >/dev/null; say "учебный каталог загружен" ;;
    *) sed -n '2,10p' "$0"; exit 2 ;;
  esac
}

if [ "${1:-}" = deploy ] || [ "${1:-}" = rollback ]; then
  main "$@" 2>&1 | tee "$LOGS/$STAMP-$1.log"
else
  main "$@"
fi
