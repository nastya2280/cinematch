// Профиль, список групп и имена людей хранятся в браузере: в API нет входа по паролю,
// списка «мои группы» и поиска людей по имени.
const read = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};
const write = (key, value) => {
  try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch { return false; }
};

export const session = {
  user: read("cinematch.user", null),      // {user_id, name, token}
  groups: read("cinematch.groups", []),    // [{group_id, name}]
  personal: read("cinematch.personal", null),   // группа из одного участника для «Для меня»

  signIn({ user_id, name, token }) {
    this.user = { user_id, name, token };
    this.groups = [];
    this.personal = null;
    const saved = write("cinematch.user", this.user);
    write("cinematch.groups", []);
    write("cinematch.personal", null);
    return saved;
  },
  signOut() {
    this.user = null; this.groups = []; this.personal = null;
    ["user", "groups", "personal"].forEach((k) => localStorage.removeItem(`cinematch.${k}`));
  },
  remember({ group_id, name }) {
    this.groups = [{ group_id, name }, ...this.groups.filter((g) => g.group_id !== group_id)];
    write("cinematch.groups", this.groups);
  },
  forget(groupId) {
    this.groups = this.groups.filter((g) => g.group_id !== groupId);
    write("cinematch.groups", this.groups);
  },
  setPersonal(id) { this.personal = id; write("cinematch.personal", id); },
};

const people = read("cinematch.people", {});
export const rememberPerson = (id, name) => { people[id] = name; write("cinematch.people", people); };
export const personName = (id, role) => people[id] || `${role} № ${id}`;
