"""Нагрузочный тест NFR-01: 95% запросов поиска не дольше 2 секунд при 10 одновременных пользователях.

Запуск: python scripts/load_test.py --base-url http://127.0.0.1:3000 --users 10 --duration 60

Каждый пользователь отправляет следующий запрос сразу после ответа на предыдущий: это жёстче,
чем живые люди с паузами. Только чтение. Отчёт: reports/load_test.csv. Код 1, если порог не выполнен.
"""
import argparse
import csv
import json
import random
import statistics
import sys
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

LIMIT_MS = 2000
SCENARIOS = {
    "поиск по названию": lambda r, g: {"q": r.choice(["фильм", "ночь", "дом", "ма"]), "limit": 24},
    "фильтры": lambda r, g: {"genres": r.choice(g), "min_rating": 7, "year_from": 2000, "year_to": 2010, "limit": 24},
    "без фильтров": lambda r, g: {"page": r.randint(1, 5), "limit": 24},
    "пустой результат": lambda r, g: {"q": "Ыыыфильмкоторогонет", "limit": 24},
}


def get(url):
    with urlopen(url, timeout=15) as response:
        return response.status, json.load(response)


def user(number, base, genres, stop_at, rows, lock):
    rand = random.Random(number)
    while time.monotonic() < stop_at:
        name = rand.choice(list(SCENARIOS))
        url = f"{base}/api/movies?{urlencode(SCENARIOS[name](rand, genres))}"
        started = time.perf_counter()
        try:
            status, body = get(url)
            ok = status == 200 and "items" in body
        except HTTPError as error:
            status, ok = error.code, False
        except (OSError, ValueError):
            status, ok = "нет ответа", False
        elapsed = (time.perf_counter() - started) * 1000
        with lock:
            rows.append({"user": number, "scenario": name, "status": status, "ok": ok, "ms": round(elapsed, 1)})


def main():
    parser = argparse.ArgumentParser(description="Нагрузочный тест поиска")
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--duration", type=int, default=60)
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    genres = [genre["id"] for genre in get(base + "/api/genres")[1]]
    total = get(base + "/api/movies?limit=1")[1]["total"]
    if not genres or not total:
        sys.exit("Каталог пуст, измерять нечего")

    rows, lock = [], threading.Lock()
    stop_at = time.monotonic() + args.duration
    threads = [threading.Thread(target=user, args=(n, base, genres, stop_at, rows, lock)) for n in range(args.users)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    Path("reports").mkdir(exist_ok=True)
    with open("reports/load_test.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    times = [row["ms"] for row in rows]
    share = 100 * sum(row["ok"] and row["ms"] <= LIMIT_MS for row in rows) / len(rows)
    print(f"Каталог: {total} фильмов; пользователей: {args.users}; длительность: {args.duration} с")
    print(f"Запросов: {len(rows)} ({len(rows) / args.duration:.0f} в секунду), ошибок: {sum(not row['ok'] for row in rows)}")
    print(f"Медиана {statistics.median(times):.0f} мс, p95 {statistics.quantiles(times, n=20)[18]:.0f} мс, максимум {max(times):.0f} мс")
    for name in SCENARIOS:
        part = [row["ms"] for row in rows if row["scenario"] == name]
        if len(part) > 1:
            print(f"  {name}: {len(part)} запросов, p95 {statistics.quantiles(part, n=20)[18]:.0f} мс")
    print(f"Успешно и не дольше 2 с: {share:.2f}% (нужно не меньше 95%)")
    return 0 if share >= 95 else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
