import { USE_MOCK } from "./api.js";
import { catalogView } from "./catalog.js";
import { groupsView, groupView, joinView, picksView } from "./groups.js";
import { movieView } from "./movie.js";
import { profileView } from "./profile.js";
import { session } from "./store.js";
import { h, notice } from "./ui.js";

const ROUTES = [
  [/^$/, catalogView, "Каталог", "catalog"],
  [/^movie\/(\d+)$/, movieView, "Фильм", "catalog"],
  [/^picks$/, picksView, "Для меня", "picks"],
  [/^groups$/, groupsView, "Группы", "groups"],
  [/^groups\/([^/]+)$/, groupView, "Группа", "groups"],
  [/^join\/([^/]+)$/, joinView, "Приглашение", "groups"],
  [/^profile$/, profileView, "Профиль", "profile"],
];
const main = document.getElementById("main");
let leave = new AbortController();
let catalog = null;   // последняя выдача: «Назад» возвращает её на то же место без нового запроса
let onCatalog = false;

const setTitle = (text) => { document.title = `${text} | Синемэтч`; };

function showProfile() {
  document.getElementById("nav-profile").textContent = session.user ? session.user.name : "Профиль";
}

function render(first = false) {
  const hash = location.hash.replace(/^#\/?/, "");
  const at = hash.indexOf("?");
  const path = at < 0 ? hash : hash.slice(0, at);
  const search = at < 0 ? "" : hash.slice(at + 1);
  const route = ROUTES.find(([pattern]) => pattern.test(path));
  leave.abort();
  leave = new AbortController();
  onCatalog = route?.[1] === catalogView;
  for (const link of document.querySelectorAll("[data-nav]")) {
    if (link.dataset.nav === route?.[3]) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  setTitle(route?.[2] || "Страница не найдена");

  if (onCatalog && catalog?.hash === location.hash && catalog.root.querySelector(".grid")) {
    main.replaceChildren(catalog.root);
    scrollTo({ top: catalog.top, behavior: "instant" });
    return;
  }
  const root = h("div", { class: "view" });
  main.replaceChildren(root);
  if (onCatalog) catalog = { root, hash: location.hash, top: 0 };
  scrollTo({ top: 0, behavior: "instant" });
  if (!first) main.focus({ preventScroll: true });
  if (!route) {
    root.append(h("div", { class: "page" }, notice("Такой страницы нет", "", h("a", { class: "btn", href: "#/" }, "Открыть каталог"))));
    return;
  }
  route[1](root, {
    args: path.match(route[0]).slice(1), query: new URLSearchParams(search), signal: leave.signal, setTitle, refresh: () => render(),
  });
}

// Запоминаем место в каталоге до перехода к фильму. Адрес берём здесь же: фильтры меняют его без перехода.
main.addEventListener("click", (event) => {
  if (onCatalog && event.target.closest("a.card")) { catalog.hash = location.hash; catalog.top = scrollY; }
});
document.addEventListener("session", showProfile);
addEventListener("hashchange", () => render());
// Иначе браузер прокрутит страницу раньше, чем каталог вернётся на место.
history.scrollRestoration = "manual";
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); main.focus(); });
if (USE_MOCK) document.body.prepend(h("p", { class: "mock", test: "mock-mode" }, "Демонстрационный режим: данные выдуманы, сервер не используется"));
showProfile();
render(true);
