#!/usr/bin/env bash
# Все проверки интерфейса одной командой, описание в docs/code-review.md.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1 PYTHONUTF8=1   # Git Bash на Windows
export COMPOSE_PROJECT_NAME=cinematch-ui-test
export DB_NAME=cinematch_ui DB_USER=cinematch_ui DB_PASSWORD="ui-$RANDOM$RANDOM$RANDOM" TMDB_TOKEN=""
PYTHON="${PYTHON:-}"
for candidate in python3 python; do
  if [ -z "$PYTHON" ] && "$candidate" -c 'import playwright, pytest' >/dev/null 2>&1; then PYTHON="$candidate"; fi
done
[ -n "$PYTHON" ] || { echo "Установите requirements-dev.txt и requirements-ui.txt"; exit 1; }

if command -v node >/dev/null; then
  for file in frontend/public/*.js frontend/public/js/*.js; do node --check "$file"; done
  echo "Синтаксис JavaScript: OK"
else
  echo "Node.js не найден: синтаксис отдельно не проверен, ошибку покажут тесты в браузере"
fi

finish() {
  local code=$?
  [ "$code" -eq 0 ] || docker compose logs --tail 50
  docker compose down --volumes >/dev/null 2>&1 || true
  exit "$code"
}
trap finish EXIT
docker compose up --build --detach --wait >/dev/null
for _ in $(seq 30); do curl --fail --silent --output /dev/null http://127.0.0.1:3000/api/health && break; sleep 1; done
docker compose exec -T db sh -c 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < frontend/demo_catalog.sql
mkdir -p reports
APP_URL=http://127.0.0.1:3000 "$PYTHON" -m pytest tests/ui -q --junitxml=reports/ui-tests.xml
