// Ответы без Backend для USE_MOCK: тот же формат, что у API, и тот же расчёт подборки, что в app/scoring.py.
// Данные живут до перезагрузки страницы. Поиск «ошибка сервера» отвечает 503, чтобы проверить экран ошибки.
const catalog = await (await fetch("mock/catalog.json")).json();
const users = new Map(), groups = new Map();
const NO_PREFERENCES = { genres: [], min_rating: null, year_from: null, year_to: null, max_runtime: null, actor_id: null, director_id: null, q: null };

const reply = (data, status = 200) => ({ ok: status < 400, status, data });
const fail = (status, details) => reply({ error: "mock", details }, status);
const brief = ({ cast, directors, ...movie }) => movie;
const includes = (movie, q) => [movie.title, movie.original_title].some((t) => t?.toLowerCase().includes(q.trim().toLowerCase()));

const SORT = {
  popular: () => 0, rating: (a, b) => (b.rating ?? -1) - (a.rating ?? -1),
  newest: (a, b) => (b.year ?? -1) - (a.year ?? -1), oldest: (a, b) => (a.year ?? 9999) - (b.year ?? 9999),
  title: (a, b) => a.title.localeCompare(b.title, "ru"),
};

function fits(movie, p, soft = false) {
  const low = (value, bound, delta) => bound === null || (value !== null && value >= bound - (soft ? delta : 0));
  const high = (value, bound, delta) => bound === null || (value !== null && value <= bound + (soft ? delta : 0));
  return (p.actor_id === null || movie.cast.some((c) => c.id === p.actor_id))
    && (p.director_id === null || movie.directors.some((d) => d.id === p.director_id))
    && (!p.q || includes(movie, p.q))
    && low(movie.rating, p.min_rating, 0.5) && low(movie.year, p.year_from, 5)
    && high(movie.year, p.year_to, 5) && high(movie.runtime, p.max_runtime, 15);
}

function movies(params) {
  if (params.get("q")?.toLowerCase() === "ошибка сервера") return fail(503);
  const number = (name) => (params.has(name) ? Number(params.get(name)) : null);
  const genres = (params.get("genres") || "").split(",").filter(Boolean).map(Number);
  const wanted = { ...NO_PREFERENCES, q: params.get("q") };
  for (const name of ["min_rating", "year_from", "year_to", "max_runtime", "actor_id", "director_id"]) wanted[name] = number(name);
  const found = catalog.movies.filter((m) => fits(m, wanted) && (!genres.length || m.genres.some((g) => genres.includes(g))))
    .sort(SORT[params.get("sort") || "popular"]);
  const page = number("page") || 1, limit = number("limit") || 20;
  return reply({ items: found.slice((page - 1) * limit, page * limit).map(brief), page, limit, total: found.length });
}

function recommend(group, params) {
  const mode = params.get("mode") || "strict";
  const members = group.members.map((id) => users.get(id));
  const list = [];
  for (const movie of catalog.movies) {
    const match = members.map((u) => ({
      user_id: u.user_id,
      score: u.preferences.genres.length ? u.preferences.genres.filter((g) => movie.genres.includes(g)).length / u.preferences.genres.length : 1,
      meets_constraints: fits(movie, u.preferences), meets_relaxed_constraints: fits(movie, u.preferences, true),
    }));
    const passed = match.filter((m) => m.meets_constraints).length;
    if (mode === "strict" && passed < match.length) continue;
    if (mode === "relaxed" && !match.every((m) => m.meets_relaxed_constraints)) continue;
    const scores = match.map((m) => m.score);
    const group_score = 0.6 * Math.min(...scores) + 0.4 * scores.reduce((a, b) => a + b, 0) / scores.length;
    list.push({ rank: [mode === "compromise" ? passed : Number(passed === match.length), group_score, movie.rating || 0],
      movie: brief(movie), group_score, match_per_user: match, relaxed: mode === "relaxed" && passed < match.length });
  }
  list.sort((a, b) => b.rank[0] - a.rank[0] || b.rank[1] - a.rank[1] || b.rank[2] - a.rank[2]);
  return reply(list.slice(0, Number(params.get("limit")) || 20).map(({ rank, ...item }) => item));
}

export async function respond(path, { method, headers, body }, params) {
  await new Promise((done) => setTimeout(done, 150));   // чтобы индикатор загрузки был виден
  const [root, id, action] = path.slice(1).split("/");
  const data = body ? JSON.parse(body) : {};
  if (root === "genres") return reply(catalog.genres);
  if (root === "movies" && !id) return movies(params);
  if (root === "movies") {
    const movie = catalog.movies.find((m) => m.id === Number(id));
    return movie ? reply(movie) : fail(404);
  }
  if (root === "users" && !id) {
    const user = { user_id: crypto.randomUUID(), name: data.name, created_at: new Date().toISOString(), token: crypto.randomUUID() };
    users.set(user.user_id, { ...user, preferences: { ...NO_PREFERENCES } });
    return reply(user, 201);
  }
  const me = [...users.values()].find((u) => headers.Authorization === `Bearer ${u.token}`);
  if (!me) return fail(401);
  const show = (g) => ({ ...g, members: g.members.map((m) => ({ ...users.get(m).preferences, user_id: m, name: users.get(m).name })) });
  if (root === "users") {
    if (method === "PUT") me.preferences = { ...NO_PREFERENCES, ...data };
    return reply(me.preferences);
  }
  if (!id) {
    const group = { group_id: crypto.randomUUID(), name: data.name, created_by: me.user_id, created_at: new Date().toISOString(), members: [me.user_id] };
    groups.set(group.group_id, group);
    return reply(show(group), 201);
  }
  const group = groups.get(id);
  if (!group) return fail(404);
  if (action === "members" && !group.members.includes(me.user_id)) group.members.push(me.user_id);
  if (!group.members.includes(me.user_id)) return fail(403);
  return action === "recommendations" ? recommend(group, params) : reply(show(group));
}
