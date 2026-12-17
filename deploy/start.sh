#!/bin/sh
# База на хостинге может подняться позже сайта, поэтому миграции пробуем несколько раз.
export CINEMATCH_COMMIT_SHA="${RENDER_GIT_COMMIT:-$CINEMATCH_COMMIT_SHA}"
tries=0
until python -m app.migrate; do
  tries=$((tries + 1))
  [ "$tries" -lt 20 ] || exit 1
  sleep 5
done
python -m deploy.fill_catalog &
exec uvicorn deploy.site:app --host 0.0.0.0 --port "${PORT:-10000}" --proxy-headers --forwarded-allow-ips '*'
