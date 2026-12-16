import { api, LOAD_ERROR } from "./api.js";
import { hasPreferences, lostProfile, signUp } from "./profile.js";
import { personName, session } from "./store.js";
import { busy, button, count, genreNames, h, loading, notice, poster, problem, rating, runtime, toast } from "./ui.js";

const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;
const MODES = [
  ["strict", "Подходит всем", "Выполнены условия каждого участника.", "Выполнены все ваши условия."],
  ["relaxed", "Чуть мягче", "Рейтинг может быть ниже на 0,5, годы отличаться на 5 лет, длительность на 15 минут."],
  ["compromise", "Компромисс", "Сначала фильмы, которые подходят большинству."],
];
const inviteLink = (id) => `${location.origin}${location.pathname}#/join/${id}`;

// Кресло участника: занято, если фильм подходит; наполовину, если подходит с послаблением; пусто, если нет.
function seat(name, match, isMe) {
  const kind = !match ? "" : match.meets_constraints ? "yes" : match.meets_relaxed_constraints ? "near" : "no";
  const text = { yes: "подходит", near: "почти подходит", no: "не подходит", "": "" }[kind];
  return h("li", { class: `seat ${kind}`, title: text ? `${name}: ${text}` : name },
    h("span", { class: "chair", "aria-hidden": "true" }, name.trim().slice(0, 1).toUpperCase()),
    h("span", { class: "seat-name" }, isMe ? "Вы" : name, text && h("span", { class: "sr" }, `: ${text}`)));
}

// Пояснение, почему фильм в подборке (FR-13): только то, что следует из ответа API.
function reason(item, members, genres) {
  const wanted = new Set(members.flatMap((m) => m.genres));
  const common = genreNames(item.movie.genres.filter((id) => wanted.has(id)), genres);
  const fits = item.match_per_user.filter((m) => m.meets_constraints).length;
  const parts = [];
  if (common.length) parts.push(`${common.length > 1 ? "Любимые жанры" : "Любимый жанр"}: ${common.join(", ").toLowerCase()}.`);
  if (members.length > 1 && fits < members.length) {
    parts.push(fits ? `По всем условиям подходит ${fits} из ${members.length}.` : "Полностью не подходит никому, но это один из ближайших вариантов.");
  } else if (fits < members.length) parts.push("Выходит за ваши рамки.");
  else if (!common.length && members.some(hasPreferences)) parts.push(members.length > 1 ? "Подходит под условия всех." : "Подходит под ваши условия.");
  return parts.join(" ");
}

function pick(item, members, genres, solo) {
  const { movie } = item;
  const facts = [movie.year, runtime(movie.runtime), genreNames(movie.genres, genres).slice(0, 3).join(", ")].filter(Boolean);
  const why = reason(item, members, genres);
  return h("li", { class: "pick", test: "recommendation" },
    h("a", { class: "pick-poster", href: `#/movie/${movie.id}`, tabindex: "-1", "aria-hidden": "true" }, poster(movie)),
    h("div", { class: "pick-text" },
      h("h3", {}, h("a", { href: `#/movie/${movie.id}`, test: "movie-title" }, movie.title)),
      h("p", { class: "facts" }, movie.rating !== null && h("span", { class: "score" }, rating(movie.rating)), facts.map((f) => h("span", {}, String(f)))),
      why && h("p", { class: "why", test: "reason" }, why),
      !solo && h("ul", { class: "seats", "aria-label": "Кому подходит" }, members.map((m) =>
        seat(m.name, item.match_per_user.find((x) => x.user_id === m.user_id), m.user_id === session.user.user_id)))));
}

// Список рекомендаций с режимами и кнопкой обновления. Общий для группы и «Для меня».
function recommendations({ groupId, genres, getMembers, reload, solo, signal }) {
  // В личной подборке один участник, поэтому компромисс с другими не нужен.
  const choices = solo ? MODES.slice(0, 2).map(([id, text, about, own]) => [id, id === "strict" ? "Точно по условиям" : text, own || about]) : MODES;
  let mode = "strict", latest = 0, filled = false;
  const list = h("div", { class: "picks-box" });
  const hint = h("p", { class: "muted" }, choices[0][2]);
  const warning = h("p", { class: "warn", role: "alert" });
  const modes = h("fieldset", { class: "modes", test: "modes" }, h("legend", { class: "sr" }, "Насколько строго подбирать"),
    choices.map(([id, text, about]) => h("label", { class: "chip" },
      h("input", { type: "radio", name: "mode", value: id, checked: id === mode, onchange: () => { mode = id; hint.textContent = about; filled = false; load(); } }),
      h("span", {}, text))));

  async function load(refreshMembers = false) {
    const own = ++latest;
    warning.textContent = "";
    if (!filled) list.replaceChildren(loading("Подбираем фильмы"));
    try {
      if (refreshMembers) await reload();
      const items = await api.recommendations(groupId, mode);
      if (own !== latest || signal.aborted) return;
      const members = getMembers();
      filled = true;
      if (items.length) { list.replaceChildren(h("ol", { class: "picks" }, items.map((i) => pick(i, members, genres, solo)))); return; }
      const softer = choices[choices.findIndex(([id]) => id === mode) + 1];
      list.replaceChildren(h("div", { class: "state", test: "empty-state" },
        h("p", { class: "state-title" }, solo ? "Под ваши условия ничего не нашлось" : "Фильма, который подходит всем, не нашлось"),
        h("p", {}, softer ? "Попробуйте режим мягче или измените предпочтения." : "Попробуйте изменить предпочтения."),
        h("div", { class: "row" }, softer && button(`Показать «${softer[1]}»`, () => modes.querySelector(`[value=${softer[0]}]`).click()),
          h("a", { class: "btn quiet", href: "#/profile" }, "Изменить предпочтения"))));
    } catch {
      if (own !== latest || signal.aborted) return;
      // Прежний список остаётся на экране (US-10).
      if (filled) warning.textContent = "Не удалось обновить подборку, показана прежняя.";
      else list.replaceChildren(problem(() => load(refreshMembers), LOAD_ERROR));
    }
  }
  const refresh = button("Обновить подборку", () => busy(refresh, () => load(true)), "quiet");
  refresh.dataset.testid = "refresh";
  load();
  return h("section", { class: "recs" }, h("div", { class: "recs-head" }, h("h2", {}, "Что посмотреть"), refresh),
    modes, hint, warning, list);
}

const describe = (m, genres) => {
  if (!hasPreferences(m)) return "Предпочтений пока нет";
  const { year_from: from, year_to: to } = m;
  const years = from && to ? `${from}–${to} годы` : from ? `с ${from} года` : to ? `по ${to} год` : "";
  return [
    genreNames(m.genres, genres).join(", "),
    m.min_rating !== null && `рейтинг от ${rating(m.min_rating)}`,
    years,
    m.max_runtime && `до ${runtime(m.max_runtime)}`,
    m.actor_id && personName(m.actor_id, "Актёр"), m.director_id && personName(m.director_id, "Режиссёр"),
    m.q && `в названии «${m.q}»`,
  ].filter(Boolean).join("; ");
};

export async function picksView(root, { refresh, signal }) {
  const box = h("div", { class: "page" });
  root.append(box);
  if (!session.user) {
    box.append(h("h1", {}, "Для меня"), signUp("Создайте профиль и отметьте любимые жанры: подберём фильмы под них.", () => { location.hash = "#/profile"; }));
    return;
  }
  async function load() {
    box.replaceChildren(loading("Загружаем предпочтения"));
    try {
      let [me, genres] = await Promise.all([api.preferences(), api.genres()]);
      if (signal.aborted) return;
      if (!hasPreferences(me)) {
        box.replaceChildren(h("h1", {}, "Для меня"), notice("Пока не знаем, что вы любите",
          "Отметьте жанры, годы или рейтинг, и здесь появится подборка.", h("a", { class: "btn", href: "#/profile" }, "Заполнить предпочтения")));
        return;
      }
      // В API подбор есть только у групп, поэтому личная подборка считается в группе из одного человека.
      const create = async () => session.setPersonal((await api.createGroup("Личная подборка")).group_id);
      if (!session.personal) await create();
      else await api.group(session.personal).catch((e) => { if (e.status === 404 || e.status === 403) return create(); throw e; });
      if (signal.aborted) return;
      const about = h("span", {}, describe(me, genres));
      box.replaceChildren(h("h1", {}, "Для меня"), h("p", { class: "lead" }, "Учитываем: ", about, ". ", h("a", { href: "#/profile" }, "Изменить")), recommendations({
        groupId: session.personal, genres, solo: true, signal,
        getMembers: () => [{ ...me, user_id: session.user.user_id, name: session.user.name }],
        reload: async () => { me = await api.preferences(); about.textContent = describe(me, genres); },
      }));
    } catch (error) {
      if (!signal.aborted) box.replaceChildren(error.status === 401 ? lostProfile(refresh) : problem(load));
    }
  }
  await load();
}

export async function groupsView(root, { refresh }) {
  const box = h("div", { class: "page" }, h("h1", {}, "Группы"));
  root.append(box);
  if (!session.user) {
    box.append(signUp("Соберите компанию, и мы найдём фильм, который устроит всех. Сначала представьтесь.", refresh));
    return;
  }
  const form = (id, label, action, hint, handler) => {
    const error = h("span", { class: "field-error", role: "alert" });
    const input = h("input", { id, autocomplete: "off", maxlength: id === "group-name" ? 80 : 300, test: id });
    const submit = h("button", { class: "btn", type: "submit" }, action);
    return h("form", { novalidate: true, onsubmit: (e) => {
      e.preventDefault();
      error.textContent = "";
      busy(submit, async () => { error.textContent = await handler(input.value.trim()) || ""; });
    } }, h("div", { class: "field" }, h("label", { for: id }, label), input, error, h("span", { class: "muted" }, hint)), submit);
  };
  box.append(h("div", { class: "two" },
    form("group-name", "Новая группа", "Создать группу", "Например, «Пятница у Ани»", async (name) => {
      if (!name) return "Введите название группы";
      try {
        const group = await api.createGroup(name);
        session.remember(group);
        location.hash = `#/groups/${group.group_id}`;
      } catch (error) {
        if (error.status !== 401) return "Не удалось создать группу. Попробуйте ещё раз.";
        box.replaceChildren(lostProfile(refresh));
      }
      return "";
    }),
    form("group-code", "Вас пригласили", "Войти в группу", "Вставьте ссылку или код из приглашения", async (text) => {
      const id = text.match(UUID)?.[0];
      if (!id) return "Это не похоже на ссылку или код приглашения";
      location.hash = `#/join/${id}`;
      return "";
    })));
  box.append(h("h2", {}, "Ваши группы"), session.groups.length
    ? h("ul", { class: "group-list" }, session.groups.map((g) => h("li", {}, h("a", { href: `#/groups/${g.group_id}` }, g.name))))
    : h("p", { class: "muted" }, "Здесь появятся группы, которые вы создадите или откроете по приглашению."));
}

const notFound = () => notice("Группа не найдена", "Проверьте ссылку или попросите прислать её ещё раз.", h("a", { class: "btn", href: "#/groups" }, "К группам"));

export async function joinView(root, { args: [id], refresh, signal }) {
  const box = h("div", { class: "page" });
  root.append(box);
  if (!UUID.test(id || "")) { box.append(notFound()); return; }
  if (!session.user) {
    box.append(h("h1", {}, "Вас зовут выбирать фильм"), signUp("Представьтесь, чтобы войти в группу: имя увидят остальные участники.", refresh));
    return;
  }
  async function join() {
    box.replaceChildren(loading("Входим в группу"));
    try {
      const group = await api.joinGroup(id);
      session.remember(group);
      if (!signal.aborted) location.replace(`#/groups/${group.group_id}`);
    } catch (error) {
      if (signal.aborted) return;
      box.replaceChildren(error.status === 404 || error.status === 422 ? notFound()
        : error.status === 401 ? lostProfile(refresh) : problem(join, "Не удалось войти в группу"));
    }
  }
  await join();
}

export async function groupView(root, { args: [id], refresh, signal, setTitle }) {
  const box = h("div", { class: "page" });
  root.append(box);
  if (!session.user) { location.replace(`#/join/${id}`); return; }
  async function load() {
    box.replaceChildren(loading("Открываем группу"));
    let group, genres;
    try { [group, genres] = await Promise.all([api.group(id), api.genres()]); } catch (error) {
      if (signal.aborted) return;
      if (error.status === 404 || error.status === 422) { session.forget(id); box.replaceChildren(notFound()); }
      else if (error.status === 403) {
        box.replaceChildren(notice("Вы ещё не в этой группе", "Войдите, чтобы увидеть участников и подборку.", h("a", { class: "btn", href: `#/join/${id}` }, "Войти в группу")));
      } else box.replaceChildren(error.status === 401 ? lostProfile(refresh) : problem(load));
      return;
    }
    if (signal.aborted) return;
    session.remember(group);
    setTitle(group.name);
    const members = h("ul", { class: "members", test: "members" });
    const title = h("h2", {});
    const advice = h("p", { class: "warn" });
    const draw = () => {
      title.textContent = count(group.members.length, "участник", "участника", "участников");
      members.replaceChildren(...group.members.map((m) => h("li", {},
        h("span", { class: "chair", "aria-hidden": "true" }, m.name.trim().slice(0, 1).toUpperCase()),
        h("div", {}, h("strong", {}, m.name, m.user_id === session.user.user_id && " (вы)"), h("span", { class: "muted" }, describe(m, genres))))));
      const ready = group.members.filter(hasPreferences).length;
      const mine = group.members.find((m) => m.user_id === session.user.user_id);
      advice.replaceChildren(...(mine && !hasPreferences(mine)
        ? ["Вы не указали предпочтения, поэтому подборка их не учитывает. ", h("a", { href: "#/profile" }, "Заполнить")]
        : group.members.length === 1 ? ["Вы пока одни. Отправьте приглашение, чтобы подобрать фильм на всех."]
          : ready < group.members.length ? [`Предпочтения указали ${ready} из ${group.members.length}. Дождитесь остальных и обновите подборку.`] : []));
    };
    draw();
    const link = inviteLink(group.group_id);
    const field = h("input", { id: "invite", readonly: true, value: link, test: "invite-link", onfocus: (e) => e.target.select() });
    const copy = button("Скопировать", async () => {
      try { await navigator.clipboard.writeText(link); toast("Ссылка скопирована"); } catch { field.focus(); toast("Ссылка выделена, скопируйте её"); }
    });
    box.replaceChildren(h("h1", {}, group.name),
      h("div", { class: "group" },
        h("aside", {}, title, members,
          h("div", { class: "invite" }, h("label", { for: "invite" }, "Ссылка-приглашение"), h("div", { class: "row" }, field, copy),
            h("span", { class: "muted" }, "Войти сможет любой, у кого есть ссылка."))),
        h("div", {}, advice, recommendations({
          groupId: group.group_id, genres, signal, solo: false, getMembers: () => group.members,
          reload: async () => { group = await api.group(id); if (!signal.aborted) draw(); },
        }))));
  }
  await load();
}
