# Учебные этапы

Материалы seminar9, seminar12 и seminar13 сохранены для учебной истории и проверок качества данных. Они не входят в Docker-образ приложения.

Проверки без БД входят в `python -m pytest -q`. Полный прогон с временным кластером PostgreSQL:

```bash
python coursework/seminar13/run_quality.py
```

При необходимости задайте `PG_BIN` — каталог с initdb, pg_ctl, createdb и psql. Отчёты создаются в `coursework/seminar13/evidence/` и исключены из Git. Скрипт не использует рабочую БД или TMDB.
