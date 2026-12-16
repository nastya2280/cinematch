"""Время пользовательского запроса в браузере: ответ API и появление карточек на экране (NFR-02, SLO времени ответа).

Запуск: APP_URL=http://127.0.0.1:3000 RUNS=20 python scripts/measure_ui_latency.py
Нужен Playwright (requirements-ui.txt) и каталог с фильмами. Отчёт: reports/ui_latency.csv.
Код 1, если меньше 95% замеров уложились в 2 секунды для API или 3 секунды для экрана.
"""
import csv
import os
import statistics
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
APP_URL = os.environ["APP_URL"].rstrip("/")
RUNS = int(os.environ.get("RUNS", "20"))
QUERY = os.environ.get("QUERY", "ма")   # должно встречаться в каталоге
SCENARIOS = {
    "поиск": {"query": QUERY, "filters": {}},
    "фильтры": {"query": "", "filters": {"filter-rating": "7", "filter-year-from": "2000", "filter-year-to": "2010"}},
}


def run_once(page, scenario):
    page.goto(APP_URL)
    expect(page.get_by_test_id("movie-card").first).to_be_visible(timeout=10_000)
    for test_id, value in scenario["filters"].items():
        page.get_by_test_id(test_id).fill(value)
    box = page.get_by_test_id("search-input")
    box.fill(scenario["query"])
    # Старая выдача исчезает сразу после Enter, поэтому отмечаем её и ждём новые карточки.
    page.evaluate("document.querySelector('.grid').dataset.old = '1'")
    with page.expect_response(lambda r: urlparse(r.url).path == "/api/movies") as info:
        started = time.perf_counter()
        box.press("Enter")
    page.locator(".grid:not([data-old]) [data-testid=movie-card]").first.wait_for(timeout=10_000)
    screen_ms = (time.perf_counter() - started) * 1000
    response = info.value
    response.finished()
    return response.status, response.request.timing["responseEnd"], screen_ms


def share(values, limit):
    return 100 * sum(value <= limit for value in values) / len(values)


def main():
    rows = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for name, scenario in SCENARIOS.items():
            for run in range(RUNS + 1):   # первый запуск прогревочный, в отчёт не идёт
                context = browser.new_context()
                status, api_ms, screen_ms = run_once(context.new_page(), scenario)
                context.close()
                if run:
                    rows.append({"scenario": name, "run": run, "status": status,
                                 "api_ms": round(api_ms, 1), "screen_ms": round(screen_ms, 1)})
        browser.close()

    Path("reports").mkdir(exist_ok=True)
    with open("reports/ui_latency.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    passed = True
    for name in SCENARIOS:
        part = [row for row in rows if row["scenario"] == name]
        api = [row["api_ms"] for row in part]
        screen = [row["screen_ms"] for row in part]
        passed &= all(row["status"] == 200 for row in part) and share(api, 2000) >= 95 and share(screen, 3000) >= 95
        print(f"{name}: замеров {len(part)}; API: медиана {statistics.median(api):.0f} мс, максимум {max(api):.0f} мс, "
              f"не дольше 2 с {share(api, 2000):.0f}%; экран: медиана {statistics.median(screen):.0f} мс, "
              f"максимум {max(screen):.0f} мс, не дольше 3 с {share(screen, 3000):.0f}%")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
