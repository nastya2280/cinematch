// Единственное место, где интерфейс обращается к Backend.
import { session } from "./store.js";

const config = window.CINEMATCH_CONFIG || {};
const BASE = String(config.API_URL || "").replace(/\/+$/, "") + "/api";
const TIMEOUT = Number(config.REQUEST_TIMEOUT_MS) || 10000;

// Строка "false" тоже выключает режим: Boolean("false") дал бы true.
export const USE_MOCK = String(config.USE_MOCK ?? false) === "true";
export const LOAD_ERROR = "Не удалось загрузить данные";

export class ApiError extends Error {
  constructor(status, details) {
    super(`HTTP ${status}`);
    this.status = status;   // 0: сервер не ответил
    this.details = details;
  }
  // Имена полей, которые не принял сервер: {min_rating: "..."}
  get fields() {
    if (Array.isArray(this.details)) {
      return this.details.map((d) => d.location?.[d.location.length - 1]).filter((f) => typeof f === "string");
    }
    return this.details && typeof this.details === "object" ? Object.keys(this.details) : [];
  }
}

async function send(url, path, options, params) {
  if (USE_MOCK) return (await import("./mock.js")).respond(path, options, params);
  const response = await fetch(url, options);
  return { ok: response.ok, status: response.status, data: await response.json().catch(() => null) };
}

async function request(path, { method = "GET", body, query, auth = false, signal } = {}) {
  const params = new URLSearchParams(
    Object.entries(query || {}).filter(([, v]) => v !== "" && v !== null && v !== undefined));
  const url = `${BASE}${path}${params.size ? `?${params}` : ""}`;
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth) headers.Authorization = `Bearer ${session.user?.token || ""}`;

  const own = new AbortController();
  const timer = setTimeout(() => own.abort(), TIMEOUT);
  const cancel = () => own.abort();
  signal?.addEventListener("abort", cancel);
  try {
    const { ok, status, data } = await send(url, path, {
      method, headers, signal: own.signal, body: body === undefined ? undefined : JSON.stringify(body),
    }, params);
    signal?.throwIfAborted();   // ответ пришёл, но экран уже ждёт другой
    if (!ok) throw new ApiError(status, data?.details);
    if (data === null) throw new ApiError(0);
    return data;
  } catch (error) {
    if (signal?.aborted) throw new DOMException("replaced", "AbortError");   // запрос заменён новым
    throw error instanceof ApiError ? error : new ApiError(0);
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
  }
}

// Backend может сообщить, что каталог давно не обновлялся: строкой или объектом {code, message}.
export const warningText = (warning) => (!warning ? "" : typeof warning === "string" ? warning
  : warning.message || "Каталог может быть неактуален");

let genresPromise = null;

export const api = {
  genres() {
    genresPromise ??= request("/genres").catch((error) => { genresPromise = null; throw error; });
    return genresPromise;
  },
  movies: (query, signal) => request("/movies", { query, signal }),
  movie: (id, signal) => request(`/movies/${encodeURIComponent(id)}`, { signal }),
  createUser: (name) => request("/users", { method: "POST", body: { name } }),
  preferences: () => request(`/users/${session.user.user_id}/preferences`, { auth: true }),
  savePreferences: (body) => request(`/users/${session.user.user_id}/preferences`, { method: "PUT", body, auth: true }),
  createGroup: (name) => request("/groups", { method: "POST", body: { name }, auth: true }),
  group: (id) => request(`/groups/${encodeURIComponent(id)}`, { auth: true }),
  joinGroup: (id) => request(`/groups/${encodeURIComponent(id)}/members`, { method: "POST", body: {}, auth: true }),
  recommendations: (id, mode) => request(`/groups/${encodeURIComponent(id)}/recommendations`, { query: { mode, limit: 20 }, auth: true }),
};
