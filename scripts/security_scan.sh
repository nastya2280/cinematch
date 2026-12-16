#!/usr/bin/env bash
# Проверка безопасности поставки: секреты в Git, зависимости Python, образ контейнера.
# Запуск:  bash scripts/security_scan.sh cinematch:local
# Отчёты:  reports/security/   Код возврата: 0 — поставка разрешена, 1 — заблокирована.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
export MSYS_NO_PATHCONV=1   # Git Bash на Windows не должен менять пути внутри контейнера

IMAGE="${1:?Укажите образ: bash scripts/security_scan.sh cinematch:local}"
# Версии сканеров закреплены digest, чтобы подмена тега не попала в наш CI.
TRIVY="ghcr.io/aquasecurity/trivy:0.77.0@${TRIVY_DIGEST:-sha256:6c905f47039ccead7e05e9c452b9a880e02d5a410d7eb6b70fa71fd9f7f54a36}"
GITLEAKS="ghcr.io/gitleaks/gitleaks:v8.30.1@${GITLEAKS_DIGEST:-sha256:c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f}"
PYTHON_IMAGE="$(sed -n 's/^FROM //p' Dockerfile | head -1)"
PIP_AUDIT_VERSION="2.10.1"

ROOT="$(pwd -W 2>/dev/null || pwd)"
OUT="reports/security"
rm -rf "$OUT"
mkdir -p "$OUT"
failed=0

check() {   # check "название" команда...
  local name="$1"; shift
  echo "== $name"
  if "$@"; then echo "   OK"; else echo "   НАРУШЕНИЕ: $name"; failed=1; fi
}

secrets_in_git() {
  docker run --rm -v "$ROOT:/repo" "$GITLEAKS" git /repo --redact --no-banner \
    --report-format json --report-path "/repo/$OUT/gitleaks.json"
}

dependencies() {
  docker run --rm -v "$ROOT:/repo" -w /repo "$PYTHON_IMAGE" sh -c \
    "pip install -q --disable-pip-version-check --root-user-action=ignore pip-audit==$PIP_AUDIT_VERSION &&
     pip-audit -r requirements.lock --require-hashes --disable-pip --format json --output $OUT/pip-audit.json"
}

trivy() {
  docker run --rm -v "$ROOT:/repo" -w /repo -v cinematch-trivy-cache:/root/.cache/trivy "$TRIVY" "$@"
}

image_report() {   # полный отчёт: все уровни, в том числе уязвимости без исправления
  docker save "$IMAGE" -o "$OUT/image.tar" &&
    trivy image --quiet --input "$OUT/image.tar" --scanners vuln,secret \
      --format json --output "$OUT/trivy.json" &&
    trivy image --quiet --skip-db-update --input "$OUT/image.tar" --scanners vuln,secret \
      --format table --output "$OUT/trivy.txt"
}

image_gate() {     # блокируем HIGH/CRITICAL, для которых исправление уже вышло, и любые секреты
  trivy image --quiet --skip-db-update --input "$OUT/image.tar" --scanners vuln,secret \
    --severity HIGH,CRITICAL --ignore-unfixed --table-mode detailed --exit-code 1
}

not_root() {
  local user
  user="$(docker run --rm --entrypoint id "$IMAGE" -un)"
  echo "   пользователь: $user"
  [ "$user" = "cine" ]
}

check "секреты в истории Git" secrets_in_git
check "известные уязвимости зависимостей" dependencies
check "отчёт по образу" image_report
check "HIGH/CRITICAL с исправлением и секреты в слоях образа" image_gate
check "запуск не от root" not_root
rm -f "$OUT/image.tar"

if [ "$failed" -ne 0 ]; then echo "ИТОГ: поставка заблокирована, отчёты в $OUT"; exit 1; fi
echo "ИТОГ: нарушений нет, отчёты в $OUT"
