"""Сценарии интерфейса в настоящем браузере на живом API и каталоге frontend/demo_catalog.sql.

Запуск описан в docs/frontend.md. Без APP_URL и Playwright тесты пропускаются.
"""
import json
import os
import re

import pytest

sync_api = pytest.importorskip("playwright.sync_api", reason="Нужен Playwright: requirements-ui.txt")
expect = sync_api.expect
APP_URL = os.getenv("APP_URL", "").rstrip("/")
pytestmark = pytest.mark.skipif(not APP_URL, reason="Нужен APP_URL запущенного стенда")
EMPTY = "Фильмы не найдены. Попробуйте изменить запрос или смягчить фильтры"


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as playwright:
        instance = playwright.chromium.launch()
        yield instance
        instance.close()


@pytest.fixture
def open_page(browser):
    """Каждый вызов — отдельный человек со своим хранилищем браузера."""
    contexts, errors = [], []

    def start(path="", width=1280):
        context = browser.new_context(viewport={"width": width, "height": 900})
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(f"{APP_URL}/{path}")
        return page

    yield start
    for context in contexts:
        context.close()
    assert errors == []


def cards(page):
    return page.get_by_test_id("movie-card")


def search(page, text):
    page.get_by_test_id("search-input").fill(text)
    page.get_by_test_id("search-input").press("Enter")


def genre(page, name):
    page.get_by_test_id("filter-genres").get_by_label(name, exact=True).check()


def sign_up(page, name):
    page.get_by_test_id("profile-name").fill(name)
    page.get_by_test_id("create-profile").click()


def prefer(page, *genres, **numbers):
    page.goto(f"{APP_URL}/#/profile")
    for name in genres:
        genre(page, name)
    for test_id, value in numbers.items():
        page.get_by_test_id(f"filter-{test_id}").fill(value)
    page.get_by_test_id("save-preferences").click()
    expect(page.get_by_text("Предпочтения сохранены")).to_be_visible()


def test_search_by_part_of_title(open_page):
    page = open_page()
    expect(cards(page)).to_have_count(24)
    with page.expect_response(re.compile(r"/api/movies\?")) as info:
        search(page, "трам")
    assert "q=" in info.value.url
    expect(cards(page)).to_have_count(1)
    expect(cards(page).get_by_test_id("movie-title")).to_have_text("Ночной трамвай")
    expect(page.get_by_test_id("loading")).to_have_count(0)


def test_load_more(open_page):
    page = open_page()
    page.get_by_role("button", name="Показать ещё").click()
    expect(cards(page)).to_have_count(26)
    ids = cards(page).evaluate_all("items => items.map(i => i.dataset.id)")
    assert len(set(ids)) == 26
    expect(page.get_by_role("button", name="Показать ещё")).to_have_count(0)


def test_filters_change_list_without_reload(open_page):
    page = open_page()
    page.evaluate("window.sameDocument = true")
    genre(page, "драма")
    page.get_by_test_id("filter-rating").fill("7,5")
    page.get_by_test_id("filter-year-from").fill("2000")
    page.get_by_test_id("filter-year-to").fill("2015")
    page.get_by_test_id("filter-runtime").fill("135")
    page.get_by_test_id("apply-filters").click()
    expect(cards(page).get_by_test_id("movie-title")).to_have_text(["Орбита молчания", "Тише, идёт съёмка"])
    assert page.evaluate("window.sameDocument") is True
    page.reload()   # адрес хранит фильтры
    expect(cards(page)).to_have_count(2)
    expect(page.get_by_test_id("filter-rating")).to_have_value("7,5")


@pytest.mark.parametrize("field,value", [("rating", "15"), ("rating", "abc"), ("year-from", "1800"), ("runtime", "0")])
def test_wrong_value_blocks_request(open_page, field, value):
    page = open_page()
    expect(cards(page)).to_have_count(24)
    sent = []
    page.on("request", lambda request: sent.append(request.url) if "/api/" in request.url else None)
    page.get_by_test_id(f"filter-{field}").fill(value)
    expect(page.get_by_test_id(f"filter-{field}")).to_have_attribute("aria-invalid", "true")
    expect(page.get_by_test_id("apply-filters")).to_be_disabled()
    page.get_by_test_id("search-input").press("Enter")
    page.wait_for_timeout(300)
    assert sent == []


def test_year_order_is_checked(open_page):
    page = open_page()
    page.get_by_test_id("filter-year-from").fill("2010")
    page.get_by_test_id("filter-year-to").fill("2000")
    expect(page.get_by_text("Этот год раньше, чем «Год от»")).to_be_visible()
    expect(page.get_by_test_id("apply-filters")).to_be_disabled()


def test_empty_result_keeps_query(open_page):
    page = open_page()
    search(page, "Ыыыфильмкоторогонет")
    expect(page.get_by_test_id("empty-state")).to_have_text(EMPTY)
    expect(cards(page)).to_have_count(0)
    expect(page.get_by_test_id("error-state")).to_have_count(0)
    expect(page.get_by_test_id("search-input")).to_have_value("Ыыыфильмкоторогонет")


def test_server_error_and_retry(open_page):
    page = open_page()
    page.route("**/api/movies?*", lambda route: route.fulfill(
        status=503, content_type="application/json", body=json.dumps({"error": "database_unavailable", "details": "db is down"})))
    page.get_by_test_id("filter-rating").fill("8")
    search(page, "Архив")
    expect(page.get_by_test_id("error-state")).to_contain_text("Не удалось загрузить данные")
    expect(page.locator("body")).not_to_contain_text("db is down")
    expect(page.get_by_test_id("loading")).to_have_count(0)
    page.unroute("**/api/movies?*")
    page.get_by_test_id("retry-button").click()
    expect(cards(page).get_by_test_id("movie-title")).to_have_text(["Архивариус"])
    expect(page.get_by_test_id("search-input")).to_have_value("Архив")
    expect(page.get_by_test_id("filter-rating")).to_have_value("8")
    expect(page.get_by_test_id("error-state")).to_have_count(0)


def test_start_without_server_and_retry(open_page):
    page = open_page("#/groups")
    page.route("**/api/**", lambda route: route.abort())
    page.goto(f"{APP_URL}/#/")
    expect(page.get_by_test_id("error-state")).to_be_visible()
    page.unroute("**/api/**")
    page.get_by_test_id("retry-button").click()
    expect(cards(page)).to_have_count(24)
    expect(page.get_by_test_id("filter-rating")).to_be_visible()


def test_old_answer_does_not_replace_new_one(open_page):
    page = open_page()
    expect(cards(page)).to_have_count(24)
    page.evaluate("""() => {
        const real = window.fetch;
        window.fetch = async (url, options) => {
            const response = await real(url, { ...options, signal: undefined });
            if (decodeURIComponent(url).includes("q=Крыши")) await new Promise((done) => setTimeout(done, 800));
            return response;
        };
    }""")
    search(page, "Крыши")
    search(page, "Подвал")
    expect(cards(page).get_by_test_id("movie-title")).to_have_text(["Подвал"])
    page.wait_for_timeout(1200)
    expect(cards(page).get_by_test_id("movie-title")).to_have_text(["Подвал"])


def test_movie_page_and_back(open_page):
    page = open_page()
    search(page, "Архив")
    cards(page).first.click()
    details = page.get_by_test_id("movie-details")
    expect(details.get_by_test_id("movie-title")).to_have_text("Архивариус")
    expect(details.get_by_test_id("movie-year")).to_have_text("2002")
    expect(details.get_by_test_id("movie-rating")).to_contain_text("8,0")
    expect(details.get_by_test_id("movie-genres")).to_contain_text("детектив")
    expect(details.get_by_test_id("poster-placeholder")).to_be_visible()
    page.go_back()
    expect(page.get_by_test_id("search-input")).to_have_value("Архив")
    expect(cards(page)).to_have_count(1)


def test_movie_without_data(open_page):
    page = open_page()
    search(page, "Без данных")
    cards(page).first.click()
    details = page.get_by_test_id("movie-details")
    expect(details.get_by_test_id("movie-overview")).to_have_text("Описание отсутствует")
    expect(details).not_to_contain_text(re.compile("null|undefined|NaN"))


def test_unknown_movie_and_page(open_page):
    page = open_page("#/movie/42")
    expect(page.get_by_text("Такого фильма в каталоге нет")).to_be_visible()
    page.goto(f"{APP_URL}/#/nothing")
    expect(page.get_by_text("Такой страницы нет")).to_be_visible()


def test_actor_opens_filtered_catalog(open_page):
    page = open_page("#/movie/1900001014")
    link = page.locator(".people a").first
    name = link.inner_text()
    link.click()
    expect(page.locator(".tag")).to_contain_text(name)
    expect(cards(page).first).to_be_visible()
    page.locator(".tag button").click()
    expect(cards(page)).to_have_count(24)


def test_preferences_and_personal_picks(open_page):
    page = open_page("#/picks")
    sign_up(page, "Аня")
    expect(page.get_by_role("heading", name="Аня")).to_be_visible()
    page.goto(f"{APP_URL}/#/picks")
    expect(page.get_by_text("Пока не знаем, что вы любите")).to_be_visible()
    prefer(page, "комедия", "драма", rating="7")
    page.goto(f"{APP_URL}/#/picks")
    picks = page.get_by_test_id("recommendation")
    # Оба жанра сразу: полное совпадение стоит первым (FR-12).
    expect(picks.first.get_by_test_id("movie-title")).to_have_text("Тише, идёт съёмка")
    expect(picks.first.get_by_test_id("reason")).to_have_text("Любимые жанры: драма, комедия.")
    page.reload()
    page.goto(f"{APP_URL}/#/profile")
    expect(page.get_by_test_id("filter-rating")).to_have_value("7")
    expect(page.get_by_test_id("filter-genres").get_by_label("комедия")).to_be_checked()


def test_failed_save_keeps_form(open_page):
    page = open_page("#/profile")
    sign_up(page, "Олег")
    genre(page, "ужасы")
    page.route("**/preferences", lambda route: route.fulfill(status=500, content_type="application/json", body="{}"))
    page.get_by_test_id("save-preferences").click()
    expect(page.get_by_text("Не удалось сохранить предпочтения")).to_be_visible()
    expect(page.get_by_test_id("filter-genres").get_by_label("ужасы")).to_be_checked()
    page.get_by_test_id("filter-rating").fill("15")
    expect(page.get_by_test_id("save-preferences")).to_be_disabled()


def test_preferred_director_keeps_other_preferences(open_page):
    page = open_page("#/profile")
    sign_up(page, "Юля")
    prefer(page, "драма", rating="6")
    page.goto(f"{APP_URL}/#/movie/1900001014")
    page.get_by_role("button", name="Добавить в предпочтения").first.click()
    expect(page.locator("#toast")).to_contain_text("добавлено в ваши предпочтения")
    page.goto(f"{APP_URL}/#/profile")
    expect(page.locator(".tag")).to_contain_text("Режиссёр:")
    expect(page.get_by_test_id("filter-rating")).to_have_value("6")


def test_two_people_choose_a_movie(open_page):
    anya = open_page("#/groups")
    sign_up(anya, "Аня")
    prefer(anya, "фантастика", rating="8")
    anya.goto(f"{APP_URL}/#/groups")
    anya.get_by_test_id("group-name").fill("Пятница")
    anya.get_by_role("button", name="Создать группу").click()
    expect(anya.get_by_text("Вы пока одни")).to_be_visible()
    link = anya.get_by_test_id("invite-link").input_value()
    assert "token" not in link and "#/join/" in link

    boris = open_page()
    boris.goto(link)
    sign_up(boris, "Борис")
    expect(boris.get_by_role("heading", name="Пятница")).to_be_visible()
    expect(boris.get_by_text("Вы не указали предпочтения")).to_be_visible()

    anya.get_by_test_id("refresh").click()
    expect(anya.get_by_test_id("members")).to_contain_text("Борис")
    expect(anya.get_by_text("Предпочтения указали 1 из 2")).to_be_visible()

    prefer(boris, "комедия", runtime="95")
    anya.get_by_test_id("refresh").click()
    expect(anya.get_by_test_id("empty-state")).to_contain_text("Фильма, который подходит всем, не нашлось")
    anya.get_by_role("button", name="Показать «Чуть мягче»").click()
    picks = anya.get_by_test_id("recommendation")
    expect(picks.first.get_by_role("list", name="Кому подходит")).to_contain_text("почти подходит")
    anya.get_by_test_id("modes").get_by_label("Компромисс").check()
    expect(picks.first.get_by_test_id("reason")).to_contain_text("По всем условиям подходит 1 из 2.")
    expect(picks).to_have_count(20)

    # Ошибка обновления не стирает прежнюю подборку (US-10).
    shown = picks.count()
    anya.route("**/recommendations?*", lambda route: route.abort())
    anya.get_by_test_id("refresh").click()
    expect(anya.get_by_text("показана прежняя")).to_be_visible()
    expect(picks).to_have_count(shown)


def test_stranger_and_wrong_invitation(open_page):
    page = open_page("#/join/00000000-0000-4000-8000-000000000000")
    sign_up(page, "Гость")
    expect(page.get_by_text("Группа не найдена")).to_be_visible()
    page.goto(f"{APP_URL}/#/groups")
    page.get_by_test_id("group-code").fill("привет")
    page.get_by_role("button", name="Войти в группу").click()
    expect(page.get_by_text("Это не похоже на ссылку или код приглашения")).to_be_visible()


def test_lost_profile_offers_new_start(open_page):
    page = open_page()
    page.evaluate("""localStorage.setItem("cinematch.user", JSON.stringify(
        {user_id: "00000000-0000-4000-8000-000000000000", name: "Старый", token: "x"}))""")
    page.goto(f"{APP_URL}/#/profile")
    page.reload()
    page.get_by_role("button", name="Удалить профиль и начать заново").click()
    expect(page.get_by_test_id("profile-name")).to_be_visible()


def test_names_are_shown_as_text(open_page):
    page = open_page("#/groups")
    sign_up(page, "<img src=x onerror=alert(1)>")
    expect(page.locator("#nav-profile")).to_have_text("<img src=x onerror=alert(1)>")
    assert page.locator("#nav-profile img").count() == 0


@pytest.mark.parametrize("width", [360, 768, 1440])
def test_no_sideways_scroll(open_page, width):
    page = open_page(width=width)
    expect(cards(page).first).to_be_visible()
    for path in ("#/", "#/movie/1900001000", "#/profile"):
        page.goto(f"{APP_URL}/{path}")
        page.wait_for_load_state("networkidle")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path


def test_browser_talks_only_to_our_server(open_page):
    page = open_page("#/groups")
    hosts = []
    page.on("request", lambda request: hosts.append(request.url))
    page.goto(f"{APP_URL}/#/")
    expect(cards(page)).to_have_count(24)
    cards(page).first.click()
    expect(page.get_by_test_id("movie-details")).to_be_visible()
    assert [url for url in hosts if not url.startswith((APP_URL, "https://image.tmdb.org/"))] == []


def test_one_letter_is_not_sent(open_page):
    page = open_page()
    expect(cards(page)).to_have_count(24)
    sent = []
    page.on("request", lambda request: sent.append(request.url) if "/api/" in request.url else None)
    search(page, "М")
    expect(page.get_by_text("Введите от 2 символов")).to_be_visible()
    page.wait_for_timeout(300)
    assert sent == []
    expect(cards(page)).to_have_count(24)


def test_second_click_does_not_repeat_request(open_page):
    """Н-7: пока ответа нет, тот же запрос второй раз не уходит, индикатор виден."""
    page = open_page()
    expect(cards(page)).to_have_count(24)
    sent, waiting = [], []
    page.route("**/api/movies?*", lambda route: (sent.append(route.request.url), waiting.append(route)))
    search(page, "Подвал")
    expect(page.get_by_test_id("loading")).to_be_visible()
    page.get_by_test_id("search-button").click()
    page.get_by_test_id("search-input").press("Enter")
    page.wait_for_timeout(300)
    assert len(sent) == 1
    waiting[0].continue_()
    expect(cards(page).get_by_test_id("movie-title")).to_have_text(["Подвал"])


def test_server_that_never_answers(open_page):
    page = open_page("#/groups")
    page.route("**/config.js", lambda route: route.fulfill(
        content_type="text/javascript", body="window.CINEMATCH_CONFIG = { API_URL: '', REQUEST_TIMEOUT_MS: 700 };"))
    page.goto(f"{APP_URL}/#/")
    page.reload()
    expect(cards(page)).to_have_count(24)
    page.route("**/api/movies?*", lambda route: None)
    search(page, "Подвал")
    expect(page.get_by_test_id("error-state")).to_contain_text("Не удалось загрузить данные")
    expect(page.get_by_test_id("loading")).to_have_count(0)


@pytest.mark.parametrize("warning", ["Каталог может быть неактуален", {"code": "STALE", "message": "Каталог может быть неактуален"}])
def test_stale_catalog_warning(open_page, warning):
    """UI-12-01, 02, 05: плашка над списком, после ответа без warning исчезает."""
    page = open_page()
    expect(page.get_by_test_id("catalog-warning")).to_be_hidden()

    def stale(route):
        answer = route.fetch()
        route.fulfill(response=answer, json={**answer.json(), "warning": warning})

    page.route("**/api/movies?*", stale)
    search(page, "Подвал")
    expect(page.get_by_test_id("catalog-warning")).to_have_text("Каталог может быть неактуален")
    expect(cards(page)).to_have_count(1)
    expect(page.get_by_test_id("error-state")).to_have_count(0)
    search(page, "Ыыыфильмкоторогонет")   # UI-12-03: пустой результат и плашка вместе
    expect(page.get_by_test_id("catalog-warning")).to_be_visible()
    expect(page.get_by_test_id("empty-state")).to_have_text(EMPTY)
    page.unroute("**/api/movies?*")
    search(page, "Крыши")
    expect(cards(page)).to_have_count(1)
    expect(page.get_by_test_id("catalog-warning")).to_be_hidden()


@pytest.mark.parametrize("width", [360, 1440])
def test_placeholder_has_poster_size(open_page, width):
    """TC-07: заглушка того же размера, что постер; сломанная картинка тоже заменяется."""
    page = open_page("#/groups", width=width)
    pixel = bytes.fromhex("47494638396101000100800000000000ffffff2c00000000010001000002024401003b")
    page.route("https://image.tmdb.org/**", lambda route: route.fulfill(body=pixel, content_type="image/gif")
               if "good" in route.request.url else route.fulfill(status=404))

    def with_posters(route):
        answer = route.fetch()
        body = answer.json()
        for movie, path in zip(body["items"], ("good", "broken")):
            movie["poster_url"] = f"https://image.tmdb.org/t/p/w500/{path}.jpg"
        route.fulfill(response=answer, json=body)

    page.route("**/api/movies?*", with_posters)
    page.goto(f"{APP_URL}/#/")
    expect(page.get_by_test_id("movie-poster")).to_have_count(1)
    expect(cards(page).nth(1).get_by_test_id("poster-placeholder")).to_be_visible()
    sizes = page.locator(".card .poster").evaluate_all(
        "items => items.slice(0, 2).map(i => { const r = i.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; })")
    assert sizes[0] == sizes[1], sizes


def test_mock_mode_works_without_server(open_page):
    page = open_page("#/groups")
    page.route("**/config.js", lambda route: route.fulfill(
        content_type="text/javascript", body="window.CINEMATCH_CONFIG = { USE_MOCK: true };"))
    sent = []
    page.on("request", lambda request: sent.append(request.url) if "/api/" in request.url else None)
    page.goto(f"{APP_URL}/#/")
    page.reload()
    sent.clear()
    expect(page.get_by_test_id("mock-mode")).to_be_visible()
    expect(cards(page)).to_have_count(24)
    search(page, "ошибка сервера")
    expect(page.get_by_test_id("error-state")).to_be_visible()
    search(page, "Архив")
    cards(page).first.click()
    expect(page.get_by_test_id("movie-details")).to_contain_text("Архивариус")
    page.goto(f"{APP_URL}/#/groups")
    sign_up(page, "Аня")
    page.goto(f"{APP_URL}/#/profile")
    genre(page, "комедия")
    genre(page, "драма")
    page.get_by_test_id("save-preferences").click()
    expect(page.get_by_text("Предпочтения сохранены")).to_be_visible()
    page.goto(f"{APP_URL}/#/picks")
    expect(page.get_by_test_id("recommendation").first.get_by_test_id("movie-title")).to_have_text("Тише, идёт съёмка")
    page.goto(f"{APP_URL}/#/groups")
    page.get_by_test_id("group-name").fill("Пятница")
    page.get_by_role("button", name="Создать группу").click()
    expect(page.get_by_test_id("members")).to_contain_text("Аня")
    assert sent == []


def test_mock_and_server_rank_movies_equally(open_page):
    """Режим mock не должен обещать другой порядок, чем настоящий API."""
    def ranked(page):
        sign_up(page, "Аня")
        expect(page.get_by_test_id("save-preferences")).to_be_visible()
        for name in ("драма", "детектив", "триллер"):
            genre(page, name)
        page.get_by_test_id("filter-rating").fill("7")
        page.get_by_test_id("save-preferences").click()
        expect(page.get_by_text("Предпочтения сохранены")).to_be_visible()
        page.goto(f"{APP_URL}/#/picks")
        expect(page.get_by_test_id("recommendation").first).to_be_visible()
        return page.get_by_test_id("recommendation").get_by_test_id("movie-title").all_inner_texts()

    live = ranked(open_page("#/profile"))
    mock = open_page("#/groups")
    mock.route("**/config.js", lambda route: route.fulfill(
        content_type="text/javascript", body="window.CINEMATCH_CONFIG = { USE_MOCK: true };"))
    mock.goto(f"{APP_URL}/#/profile")
    mock.reload()
    assert len(live) >= 10
    assert sorted(ranked(mock)) == sorted(live)
    assert mock.get_by_test_id("recommendation").first.get_by_test_id("movie-title").inner_text() == live[0]


def test_screen_matches_api_answer(open_page):
    """Семинар 15: карточки и страница фильма показывают ровно то, что пришло в JSON."""
    page = open_page("#/groups")
    with page.expect_response(re.compile(r"/api/movies\?")) as info:
        page.goto(f"{APP_URL}/#/")
    names = {g["id"]: g["name"] for g in page.request.get(f"{APP_URL}/api/genres").json()}
    items = info.value.json()["items"]
    expect(cards(page)).to_have_count(len(items))
    number = "{:.1f}".format

    def check(box, movie, genre_limit):
        expect(box.get_by_test_id("movie-title")).to_have_text(movie["title"])
        for test_id, value in (
            ("movie-year", movie["year"] and str(movie["year"])),
            ("movie-rating", movie["rating"] is not None and number(movie["rating"]).replace(".", ",")),
            ("movie-genres", ", ".join(names[g] for g in movie["genres"][:genre_limit])),
        ):
            if value:
                expect(box.get_by_test_id(test_id)).to_contain_text(value)
            else:
                expect(box.get_by_test_id(test_id)).to_have_count(0)

    for index, movie in enumerate(items):
        check(cards(page).nth(index), movie, 2)
    for short in items[:3]:
        movie = page.request.get(f"{APP_URL}/api/movies/{short['id']}").json()
        page.goto(f"{APP_URL}/#/movie/{movie['id']}")
        details = page.get_by_test_id("movie-details")
        check(details, movie, 99)
        expect(details.get_by_test_id("movie-overview")).to_have_text(movie["overview"] or "Описание отсутствует")
        for person in movie["cast"] + movie["directors"]:
            expect(details).to_contain_text(person["name"])
