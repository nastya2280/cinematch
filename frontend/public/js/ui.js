// Создание элементов и общие части экранов. Текст вставляется только как текст, без innerHTML.
import { LOAD_ERROR } from "./api.js";

export function h(tag, props, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "test") el.dataset.testid = value;
    else if (key === "value") el.value = value;
    else if (key === "style") Object.entries(value).forEach(([k, v]) => el.style.setProperty(k, v));
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export function plural(n, one, few, many) {
  const a = Math.abs(n) % 100, b = a % 10;
  if (a > 10 && a < 20) return many;
  return b === 1 ? one : b > 1 && b < 5 ? few : many;
}
export const count = (n, ...forms) => `${n.toLocaleString("ru-RU")} ${plural(n, ...forms)}`;
export const runtime = (m) => {
  if (!m) return null;
  const hours = Math.floor(m / 60), minutes = m % 60;
  return [hours && `${hours} ч`, minutes && `${minutes} мин`].filter(Boolean).join(" ");
};
export const rating = (r) => r === null ? null
  : r.toLocaleString("ru-RU", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

let toastTimer;
export function toast(text) {
  const box = document.getElementById("toast");
  box.textContent = text;
  box.classList.add("on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.classList.remove("on"), 4000);
}

export const loading = (text = "Загружаем") =>
  h("p", { class: "state loading", test: "loading", role: "status" }, text);

export const problem = (retry, text = LOAD_ERROR, hint = "Проверьте соединение и попробуйте ещё раз.") =>
  h("div", { class: "state", test: "error-state", role: "alert" },
    h("p", { class: "state-title" }, text), hint && h("p", {}, hint),
    retry && h("button", { class: "btn", type: "button", test: "retry-button", onclick: retry }, "Повторить"));

export const notice = (title, text, ...actions) =>
  h("div", { class: "state" }, h("p", { class: "state-title" }, title), text && h("p", {}, text),
    actions.length > 0 && h("div", { class: "row" }, actions));

// Нет постера: афиша из самого названия.
export function poster(movie, eager = false) {
  const placeholder = () => {
    const longest = Math.max(...movie.title.split(/\s+/).map((w) => w.length));
    const size = Math.max(11, Math.min(34, 190 / Math.max(longest, 5), 150 / Math.sqrt(movie.title.length * 2.2)));
    return h("div", { class: `poster blank tone-${(Math.imul(movie.id, 2654435761) >>> 16) % 5}`, test: "poster-placeholder", "aria-hidden": "true" },
      h("span", { style: { "font-size": `${size}cqi` } }, movie.title));
  };
  if (!movie.poster_url) return placeholder();
  const img = h("img", {
    class: "poster", src: movie.poster_url, alt: "", width: 500, height: 750,
    loading: eager ? "eager" : "lazy", decoding: "async", test: "movie-poster",
  });
  img.addEventListener("error", () => img.replaceWith(placeholder()), { once: true });
  return img;
}

export const genreNames = (ids, genres) =>
  ids.map((id) => genres.find((g) => g.id === id)?.name).filter(Boolean);

export const button = (text, onclick, kind = "") =>
  h("button", { class: `btn ${kind}`.trim(), type: "button", onclick }, text);

// Пока действие выполняется, кнопку нельзя нажать второй раз.
export async function busy(btn, action) {
  btn.disabled = true;
  btn.setAttribute("aria-busy", "true");
  try { return await action(); } finally { btn.disabled = false; btn.removeAttribute("aria-busy"); }
}
