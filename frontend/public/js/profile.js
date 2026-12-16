import { api } from "./api.js";
import { movieFields } from "./fields.js";
import { personName, session } from "./store.js";
import { busy, button, h, loading, notice, problem, toast } from "./ui.js";

export const hasPreferences = (p) => p.genres.length > 0
  || ["min_rating", "year_from", "year_to", "max_runtime", "actor_id", "director_id", "q"].some((k) => p[k] !== null);

// Форма имени: нужна в профиле, в группах и при входе по приглашению.
export function signUp(text, done) {
  const error = h("span", { class: "field-error", role: "alert" });
  const name = h("input", { id: "name", maxlength: 80, autocomplete: "nickname", test: "profile-name", required: true });
  const submit = h("button", { class: "btn", type: "submit", test: "create-profile" }, "Создать профиль");
  return h("form", {
    class: "narrow", novalidate: true, onsubmit: (e) => {
      e.preventDefault();
      if (!name.value.trim()) { error.textContent = "Введите имя"; name.focus(); return; }
      error.textContent = "";
      busy(submit, async () => {
        try {
          const saved = session.signIn(await api.createUser(name.value.trim()));
          if (!saved) toast("Браузер не сохраняет данные: профиль пропадёт, когда вы закроете страницу.");
          document.dispatchEvent(new Event("session"));
          done();
        } catch { error.textContent = "Не удалось создать профиль. Попробуйте ещё раз."; }
      });
    },
  }, h("p", {}, text),
  h("div", { class: "field" }, h("label", { for: "name" }, "Как вас зовут"), name, error),
  h("p", { class: "muted" }, "Пароля нет. Профиль хранится в этом браузере, с другого устройства его не открыть."), submit);
}

// Сервер не узнал токен: например, базу создали заново.
export const lostProfile = (refresh) => notice("Сервер не узнал ваш профиль",
  "Так бывает, если базу данных создали заново. Профиль в этом браузере можно удалить и создать новый.",
  button("Удалить профиль и начать заново", () => { session.signOut(); document.dispatchEvent(new Event("session")); refresh(); }));

export async function profileView(root, { refresh, signal }) {
  const box = h("div", { class: "page" });
  root.append(box);
  if (!session.user) {
    box.append(h("h1", {}, "Профиль"), signUp("Профиль запомнит ваши любимые жанры и пустит вас в группы.", refresh));
    return;
  }

  async function load() {
    box.replaceChildren(loading("Загружаем предпочтения"));
    let saved, genres;
    try { [saved, genres] = await Promise.all([api.preferences(), api.genres()]); } catch (error) {
      if (!signal.aborted) box.replaceChildren(error.status === 401 ? lostProfile(refresh) : problem(load));
      return;
    }
    if (signal.aborted) return;

    const state = { actor_id: saved.actor_id, director_id: saved.director_id };
    const submit = h("button", { class: "btn", type: "submit", test: "save-preferences" }, "Сохранить предпочтения");
    const status = h("p", { class: "form-status", role: "status" });
    const fields = movieFields({ genres, values: saved, onchange: (ok) => { submit.disabled = !ok; status.textContent = ""; } });
    const q = h("input", { id: "pref-q", maxlength: 120, autocomplete: "off", value: saved.q || "" });
    const people = h("div", { class: "people-filter" });
    const drawPeople = () => {
      const tags = [["actor_id", "Актёр"], ["director_id", "Режиссёр"]].filter(([k]) => state[k] !== null).map(([k, role]) =>
        h("span", { class: "tag" }, `${role}: ${personName(state[k], role)}`,
          h("button", { type: "button", "aria-label": `Убрать: ${role.toLowerCase()}`, onclick: () => { state[k] = null; drawPeople(); } }, "×")));
      people.replaceChildren(...(tags.length ? tags : [h("p", { class: "muted" }, "Актёра или режиссёра можно добавить на странице фильма.")]));
    };
    drawPeople();

    box.replaceChildren(
      h("h1", {}, session.user.name),
      h("p", { class: "lead" }, "Расскажите, что вы любите смотреть. Это учтут и ваша подборка, и все ваши группы."),
      h("form", {
        class: "prefs", novalidate: true, onsubmit: (e) => {
          e.preventDefault();
          if (!fields.validate()) return;
          busy(submit, async () => {
            try {
              await api.savePreferences({ ...fields.values(), ...state, q: q.value.trim() || null });
              status.replaceChildren("Предпочтения сохранены. ", h("a", { href: "#/picks" }, "Посмотреть подборку"));
            } catch (error) {
              fields.reject(error.fields || []);
              status.textContent = "Не удалось сохранить предпочтения. Введённое осталось в форме, попробуйте ещё раз.";
            }
          });
        },
      }, ...fields.nodes,
      h("div", { class: "field" }, h("label", { for: "pref-q" }, "Слово в названии"), q,
        h("span", { class: "muted" }, "Подойдут только фильмы, где оно есть. Обычно это поле оставляют пустым.")),
      h("div", {}, h("p", { class: "label" }, "Любимые люди"), people),
      h("div", { class: "row" }, submit), status),
      h("details", { class: "danger" }, h("summary", {}, "Удалить профиль из браузера"),
        h("p", {}, "Вернуться в этот профиль будет нельзя: восстановления у сервиса нет. В группах ваше имя останется."),
        button("Удалить из браузера", () => { session.signOut(); document.dispatchEvent(new Event("session")); refresh(); }, "quiet")));
  }
  await load();
}
