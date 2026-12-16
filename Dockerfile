# Базовый образ закреплён digest; исправления системных пакетов ставит apk upgrade при сборке.
# Как обновлять — docs/security.md.
FROM public.ecr.aws/docker/library/python:3.12-alpine@sha256:cacea6413405af7efdaae645a67f890109dc8a3b5f138162491a2e56e87306a8
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.lock .
# pip нужен только при сборке: после установки пакетов удаляем его из образа.
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir --require-hashes -r requirements.lock \
    && pip uninstall --yes pip \
    && rm requirements.lock \
    && addgroup -S cine \
    && adduser -S -D -H -s /sbin/nologin -G cine cine
# Копируем только то, что нужно для работы; файлы принадлежат root, cine их не меняет.
COPY schema.sql enrich.sql ./
COPY migrations/ migrations/
COPY etl/ etl/
COPY app/ app/
# Сведения о сборке для /api/version. Передаёт CI; в конце файла, чтобы не сбивать кеш слоёв.
ARG CINEMATCH_VERSION=unknown
ARG CINEMATCH_COMMIT_SHA=unknown
ENV CINEMATCH_VERSION=$CINEMATCH_VERSION CINEMATCH_COMMIT_SHA=$CINEMATCH_COMMIT_SHA
LABEL org.opencontainers.image.source="https://github.com/nastya2280/cinematch" \
      org.opencontainers.image.version=$CINEMATCH_VERSION \
      org.opencontainers.image.revision=$CINEMATCH_COMMIT_SHA
USER cine
EXPOSE 8000
CMD ["sh", "-c", "python -m app.migrate && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
