#!/usr/bin/env bash
# Учебный прогон поставки: две версии → реестр → обновление → откат → повторное обновление.
# Запуск: bash scripts/delivery_drill.sh <старый коммит> <новый коммит>
# Работает в отдельном Compose-проекте со своим реестром и томом, в конце удаляет только их.
set -euo pipefail
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
OLD="$(git rev-parse "${1:?старый коммит}")"; NEW="$(git rev-parse "${2:?новый коммит}")"
# Образы без пробы app.healthcheck стенд не примет. Тогда обе версии собираем из нового коммита:
# digest, версия и ответ /api/version у них всё равно разные, но код одинаковый.
if ! git cat-file -e "$OLD:app/healthcheck.py" 2>/dev/null; then
  echo "В коммите $OLD нет app/healthcheck.py, исходную версию собираем из $NEW"
  OLD="$NEW"
fi
export CINEMATCH_PROJECT="cinematch-drill"
export DB_NAME=cinematch_drill DB_USER=cinematch_drill DB_PASSWORD="${DB_PASSWORD:-drill-$RANDOM$RANDOM}" TMDB_TOKEN=""
REGISTRY_NAME=cinematch-drill-registry
REPO=localhost:5055/cinematch
[ ! -e .deploy ] || { echo "Есть .deploy от настоящего стенда, прогон остановлен"; exit 1; }

cleanup() {
  APP_IMAGE=unused docker compose -p "$CINEMATCH_PROJECT" -f compose.yaml -f compose.deploy.yaml down --volumes >/dev/null 2>&1 || true
  docker rm --force --volumes "$REGISTRY_NAME" >/dev/null 2>&1 || true
  rm -rf .deploy
}
trap cleanup EXIT
docker run --detach --name "$REGISTRY_NAME" --publish 127.0.0.1:5055:5000 \
  public.ecr.aws/docker/library/registry:2 >/dev/null

publish() {   # publish <коммит> <версия>: собирает ровно содержимое коммита и печатает ссылку с digest
  git archive "$1" | docker build --quiet --tag "$REPO:$2" \
    --build-arg "CINEMATCH_VERSION=$2" --build-arg "CINEMATCH_COMMIT_SHA=$1" - >/dev/null
  docker push --quiet "$REPO:$2" >/dev/null
  docker image inspect -f '{{join .RepoDigests "\n"}}' "$REPO:$2" | sed -n "\|^$REPO@|p"
}
old_image="$(publish "$OLD" 0.5.0-rc.1)"; echo "опубликован 0.5.0-rc.1: $old_image"
new_image="$(publish "$NEW" 0.5.0-rc.2)"; echo "опубликован 0.5.0-rc.2: $new_image"
[ "$old_image" != "$new_image" ] || { echo "Образы совпали, проверять нечего"; exit 1; }

step() { echo; echo "### $*"; }
step "1. Исходная версия";      bash scripts/release.sh deploy "$old_image"; bash scripts/release.sh seed
step "2. Обновление";           bash scripts/release.sh deploy "$new_image"
step "3. Откат";                bash scripts/release.sh rollback
step "4. Повторное обновление"; bash scripts/release.sh deploy "$new_image"; bash scripts/release.sh status
echo; echo "Прогон завершён: обновление и откат прошли"
