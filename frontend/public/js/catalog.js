import { api, LOAD_ERROR, warningText } from "./api.js";
import { movieFields } from "./fields.js";
import { personName } from "./store.js";
import { button, busy, count, genreNames, h, loading, notice, poster, problem, rating, toast } from "./ui.js";

const LIMIT = 24;
const SORTS = [["popular", "Сначала популярные"], ["rating", "По рейтингу"], ["newest", "Сначала новые"],
  ["oldest", "Сначала старые"], ["title", "По названию"]];

export const movieCard = (movie, genres) => {
  const names = genreNames(movie.genres, genres);
  return h("a", { class: "card", href: `#/movie/${movie.id}`, test: "movie-card", "data-id": movie.id },
    h("div", { class: "card-poster" }, poster(movie),
      movie.rating !== null && h("span", { class: "score", test: "movie-rating", title: "Рейтинг TMDB" }, rating(movie.rating))),
    h("h3", { test: "movie-title" }, movie.title),
    h("p", { class: "card-meta" },
      movie.year && h("span", { test: "movie-year" }, String(movie.year)),
      names.length > 0 && h("span", { test: "movie-genres" }, names.slice(0, 2).join(", "))));
};

const fromQuery = (query) => {
  const number = (name) => (query.get(name) && Number.isFinite(Number(query.get(name))) ? Number(query.get(name)) : null);
  return {
    q: query.get("q") || "",
    genres: (query.get("genres") || "").split(",").map(Number).filter((n) => Number.isInteger(n) && n > 0),
    min_rating: number("min_rating"), year_from: number("year_from"), year_to: number("year_to"),
    max_runtime: number("max_runtime"), actor_id: number("actor_id"), director_id: number("director_id"),
    sort: SORTS.some(([id]) => id === query.get("sort")) ? query.get("sort") : "popular",
  };
};

export const catalogHash = (state) => {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(state)) {
    if (value === null || value === "" || (key === "sort" && value === "popular")) continue;
    if (Array.isArray(value)) { if (value.length) params.set(key, value.join(",")); } else params.set(key, value);
  }
  return `#/${params.size ? `?${params}` : ""}`;
};

export async function catalogView(root, { query }) {
  const state = fromQuery(query);
  let genres = [], page = 1, shown = 0, current = null, inFlight = null;

  const search = h("input", {
    id: "search", class: "search", type: "search", value: state.q, maxlength: 120, autocomplete: "off",
    placeholder: "Название фильма", enterkeyhint: "search", test: "search-input",
  });
  const searchError = h("p", { class: "search-error", id: "search-error", role: "alert" });
  search.setAttribute("aria-describedby", "search-error");
  search.addEventListener("input", () => { searchError.textContent = ""; });
  const stale = h("p", { class: "warn", role: "status", test: "catalog-warning", hidden: true });
  const submit = h("button", { class: "btn bulb", type: "submit", test: "search-button" }, "Найти");
  const apply = h("button", { class: "btn", type: "submit", test: "apply-filters" }, "Показать фильмы");
  const panel = h("div", { class: "filters-body" }, loading("Загружаем жанры"));
  const total = h("p", { class: "total", "aria-live": "polite" });
  const results = h("div", { class: "results" });
  const more = h("div", { class: "more" });
  const sort = h("select", { id: "sort", test: "sort", onchange: () => run() },
    SORTS.map(([id, text]) => h("option", { value: id, selected: id === state.sort }, text)));
  let fields = null;

  const people = h("div", { class: "people-filter" });
  const drawPeople = () => people.replaceChildren(...[["actor_id", "Актёр"], ["director_id", "Режиссёр"]]
    .filter(([key]) => state[key]).map(([key, role]) => h("span", { class: "tag" }, `${role}: ${personName(state[key], role)}`,
      h("button", { type: "button", "aria-label": `Убрать фильтр: ${role.toLowerCase()}`, onclick: () => { state[key] = null; drawPeople(); run(); } }, "×"))));

  const reset = () => {
    search.value = "";
    fields?.reset();
    state.actor_id = state.director_id = null;
    sort.value = "popular";
    drawPeople();
    run();
  };

  const collect = () => Object.assign(state, { q: search.value.trim(), sort: sort.value }, fields?.values());

  const fail = (retry) => (error) => {
    if (error.name === "AbortError") return;
    total.textContent = "";
    if (error.status === 422 && fields?.reject(error.fields)) {
      results.replaceChildren(notice("Проверьте фильтры", "Одно из значений сервер не принял, оно подсвечено."));
      return;
    }
    results.replaceChildren(problem(retry));
  };

  async function load(append = false) {
    current?.abort();
    const own = current = new AbortController();
    page = append ? page + 1 : 1;
    const { genres: ids, ...rest } = state;
    if (!append) { results.replaceChildren(loading("Ищем фильмы")); total.textContent = ""; more.replaceChildren(); }
    const data = await api.movies({ ...rest, genres: ids.join(","), page, limit: LIMIT }, own.signal);
    stale.textContent = warningText(data.warning);   // только из последнего ответа
    stale.hidden = !stale.textContent;
    if (!append) {
      shown = 0;
      if (data.total === 0) {
        const filtered = state.q || ids.length || Object.entries(rest).some(([k, v]) => k !== "sort" && v);
        results.replaceChildren(filtered
          ? h("div", { class: "state" }, h("p", { class: "state-title", test: "empty-state" },
            "Фильмы не найдены. Попробуйте изменить запрос или смягчить фильтры"), button("Сбросить всё", reset, "quiet"))
          : notice("В каталоге пока нет фильмов", "Они появятся после загрузки данных из TMDB."));
        return;
      }
      results.replaceChildren(h("div", { class: "grid" }));
    }
    results.querySelector(".grid").append(...data.items.map((m) => movieCard(m, genres)));
    shown += data.items.length;
    total.textContent = `${data.total === 1 ? "Найден" : "Найдено"} ${count(data.total, "фильм", "фильма", "фильмов")}`;
    more.replaceChildren();
    if (shown < data.total && data.items.length) {
      const btn = button("Показать ещё", () => busy(btn, () => load(true)).catch((error) => {
        page -= 1;
        if (error.name !== "AbortError") toast(`${LOAD_ERROR}. Нажмите «Показать ещё» ещё раз.`);
      }), "quiet");
      more.append(btn);
    }
  }

  function run(updateUrl = true) {
    if (fields && !fields.validate()) return;
    if (search.value.trim().length === 1) { 
      searchError.textContent = "Введите от 2 символов";
      if (!results.querySelector(".grid")) results.replaceChildren();
      search.focus();
      return;
    }
    collect();
    const wanted = catalogHash(state);
    if (inFlight === wanted) return;   // такой же запрос уже отправлен, второй не нужен
    // Адрес хранит запрос: выдачу можно обновить, переслать или вернуть кнопкой «Назад».
    if (updateUrl) history.replaceState(null, "", catalogHash(state));
    inFlight = wanted;
    load().catch((error) => { stale.hidden = true; fail(() => start())(error); })
      .finally(() => { if (inFlight === wanted) inFlight = null; });
  }

  async function start() {
    results.replaceChildren(loading("Ищем фильмы"));
    try {
      if (!fields) {
        genres = await api.genres();
        fields = movieFields({ genres, values: state, onchange: (ok) => { apply.disabled = submit.disabled = !ok; } });
        panel.replaceChildren(people, ...fields.nodes, h("div", { class: "row" }, apply, button("Сбросить", reset, "quiet")));
        drawPeople();
        if (!fields.validate()) { results.replaceChildren(notice("Проверьте фильтры", "Значения вне допустимых границ подсвечены.")); return; }
      }
      run(false);
    } catch (error) { panel.replaceChildren(h("p", { class: "muted" }, "Фильтры появятся, когда сервер ответит.")); fail(start)(error); }
  }

  const wide = matchMedia("(min-width: 60rem)");
  const filters = h("details", { class: "filters", open: wide.matches }, h("summary", {}, "Фильтры"), panel);
  wide.addEventListener("change", (e) => { filters.open = e.matches; });

  root.append(h("form", { class: "catalog", novalidate: true, onsubmit: (e) => { e.preventDefault(); run(); } },
    h("div", { class: "hero" }, h("div", { class: "hero-in" },
      h("h1", {}, h("label", { for: "search" }, "Что смотрим сегодня?")),
      h("div", { class: "search-row" }, search, submit), searchError)),
    h("div", { class: "catalog-body" }, filters,
      h("section", { "aria-label": "Результаты" },
        h("div", { class: "results-head" }, total, h("label", { class: "sort" }, h("span", { class: "sr" }, "Сортировка"), sort)),
        stale, results, more))));
  await start();
}
