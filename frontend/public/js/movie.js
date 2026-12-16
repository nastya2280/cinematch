import { api } from "./api.js";
import { rememberPerson, session } from "./store.js";
import { busy, count, genreNames, h, loading, notice, poster, problem, rating, runtime, toast } from "./ui.js";

const IMAGE = "https://image.tmdb.org/t/p/w185";
const CAST_SHOWN = 12;

function person(p, role, note) {
  const key = role === "Актёр" ? "actor_id" : "director_id";
  const face = p.profile_path?.startsWith("/")
    ? h("img", { src: IMAGE + p.profile_path, alt: "", loading: "lazy", width: 185, height: 278, onerror: (e) => e.target.replaceWith(blank()) })
    : blank();
  function blank() { return h("span", { class: "face", "aria-hidden": "true" }, p.name.slice(0, 1)); }
  const prefer = h("button", {
    class: "link", type: "button", "aria-label": `Добавить в предпочтения: ${p.name}`,
    onclick: () => busy(prefer, async () => {
      try {
        // PUT заменяет предпочтения целиком, поэтому сначала читаем текущие.
        const now = await api.preferences();
        await api.savePreferences({ ...now, [key]: p.id });
        rememberPerson(p.id, p.name);
        toast(`${p.name}: добавлено в ваши предпочтения`);
      } catch { toast("Не удалось сохранить предпочтения. Попробуйте ещё раз."); }
    }),
  }, "В предпочтения");
  return h("li", {}, face, h("div", {},
    h("a", { href: `#/?${key}=${p.id}`, onclick: () => rememberPerson(p.id, p.name) }, p.name),
    note && h("span", { class: "muted" }, note), session.user && prefer));
}

export async function movieView(root, { args: [id], signal, setTitle }) {
  const box = h("div", { class: "page" });
  root.append(box);
  async function load() {
    box.replaceChildren(loading("Открываем фильм"));
    try {
      const [movie, genres] = await Promise.all([api.movie(id, signal), api.genres()]);
      if (signal.aborted) return;
      setTitle(movie.title);
      const names = genreNames(movie.genres, genres);
      const facts = [
        movie.year && h("span", { test: "movie-year" }, String(movie.year)),
        movie.runtime && h("span", {}, runtime(movie.runtime)),
        names.length > 0 && h("span", { test: "movie-genres" }, names.join(", ")),
      ].filter(Boolean);
      const cast = movie.cast.map((p) => person(p, "Актёр", p.character));
      const rest = cast.splice(CAST_SHOWN);
      const list = h("ul", { class: "people" }, cast);
      const all = h("button", { class: "btn quiet", type: "button", onclick: () => { list.append(...rest); all.remove(); } },
        `Показать ещё ${rest.length}`);
      box.replaceChildren(
        h("article", { class: "movie", test: "movie-details" },
          h("div", { class: "movie-poster" }, poster(movie, true)),
          h("div", { class: "movie-text" },
            h("h1", { test: "movie-title" }, movie.title),
            movie.original_title && movie.original_title !== movie.title && h("p", { class: "original" }, movie.original_title),
            facts.length > 0 && h("p", { class: "facts" }, facts),
            movie.rating !== null && h("p", { class: "big-score", test: "movie-rating" }, h("strong", {}, rating(movie.rating)),
              movie.vote_count ? h("span", {}, count(movie.vote_count, "оценка", "оценки", "оценок"), " на TMDB") : h("span", {}, "рейтинг TMDB")),
            movie.tagline && h("p", { class: "tagline" }, movie.tagline),
            h("p", { class: "overview", test: "movie-overview" }, movie.overview?.trim() || "Описание отсутствует"),
            movie.directors.length > 0 && [h("h2", {}, movie.directors.length > 1 ? "Режиссёры" : "Режиссёр"),
              h("ul", { class: "people" }, movie.directors.map((p) => person(p, "Режиссёр")))],
            cast.length > 0 && [h("h2", {}, "В ролях"), list, rest.length > 0 && all])));
    } catch (error) {
      if (error.name === "AbortError") return;
      const missing = error.status === 404 || error.status === 422;
      box.replaceChildren(missing
        ? notice("Такого фильма в каталоге нет", "Возможно, ссылка устарела.", h("a", { class: "btn", href: "#/" }, "Открыть каталог"))
        : problem(load));
    }
  }
  await load();
}
