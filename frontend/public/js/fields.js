// Общие поля фильтров каталога и предпочтений: одинаковые границы и подсказки, как в API.
import { h } from "./ui.js";

const THIS_YEAR = new Date().getFullYear();
const NUMBERS = [
  { name: "min_rating", label: "Рейтинг от", test: "filter-rating", min: 0, max: 10, hint: "от 0 до 10", placeholder: "7" },
  { name: "year_from", label: "Год от", test: "filter-year-from", min: 1900, max: THIS_YEAR, whole: true, hint: `от 1900 до ${THIS_YEAR}`, placeholder: "1990" },
  { name: "year_to", label: "Год до", test: "filter-year-to", min: 1900, max: THIS_YEAR, whole: true, hint: `от 1900 до ${THIS_YEAR}`, placeholder: String(THIS_YEAR) },
  { name: "max_runtime", label: "Не дольше, минут", test: "filter-runtime", min: 1, max: 1440, whole: true, hint: "от 1 до 1440", placeholder: "120" },
];

// values: {genres: [id], min_rating, ...}; onchange вызывается с true, если всё заполнено верно
export function movieFields({ genres, values, onchange = () => {} }) {
  const chosen = new Set(values.genres || []);
  const inputs = {}, errors = {};

  const read = (name) => {
    const raw = inputs[name].value.trim().replace(",", ".");
    return raw === "" ? null : Number(raw);
  };
  const setError = (name, text) => {
    errors[name].textContent = text;
    inputs[name].setAttribute("aria-invalid", text ? "true" : "false");
  };
  const validate = () => {
    let valid = true;
    for (const field of NUMBERS) {
      const value = read(field.name);
      const ok = value === null || (Number.isFinite(value) && value >= field.min && value <= field.max
        && (!field.whole || Number.isInteger(value)));
      setError(field.name, ok ? "" : `Введите число ${field.hint}`);
      valid &&= ok;
    }
    const from = read("year_from"), to = read("year_to");
    if (valid && from !== null && to !== null && from > to) {
      setError("year_to", "Этот год раньше, чем «Год от»");
      valid = false;
    }
    onchange(valid);
    return valid;
  };

  const numbers = NUMBERS.map((field) => {
    const id = `${field.name}-${Math.random().toString(36).slice(2, 7)}`;
    errors[field.name] = h("span", { class: "field-error", id: `${id}-error`, "aria-live": "polite" });
    inputs[field.name] = h("input", {
      id, name: field.name, inputmode: field.whole ? "numeric" : "decimal", autocomplete: "off",
      placeholder: field.placeholder, test: field.test, "aria-describedby": `${id}-error`,
      value: values[field.name] === null || values[field.name] === undefined ? "" : String(values[field.name]).replace(".", ","),
      oninput: validate,
    });
    return h("div", { class: "field" }, h("label", { for: id }, field.label), inputs[field.name], errors[field.name]);
  });

  const chips = genres.map((genre) => h("label", { class: "chip" },
    h("input", {
      type: "checkbox", value: genre.id, checked: chosen.has(genre.id), "data-genre": genre.id,
      onchange: (e) => { e.target.checked ? chosen.add(genre.id) : chosen.delete(genre.id); validate(); },
    }), h("span", {}, genre.name)));

  return {
    nodes: [
      h("fieldset", { class: "genres", test: "filter-genres" }, h("legend", {}, "Жанры"),
        chips.length ? h("div", { class: "chips" }, chips) : h("p", { class: "muted" }, "Каталог ещё не загружен, жанров нет.")),
      h("div", { class: "numbers" }, numbers),
    ],
    validate,
    values: () => ({
      genres: [...chosen].sort((a, b) => a - b),
      ...Object.fromEntries(NUMBERS.map(({ name }) => [name, read(name)])),
    }),
    // Ошибка 422 от сервера: подсвечиваем поле, которое он назвал
    reject: (names) => names.filter((n) => inputs[n]).map((n) => setError(n, "Сервер не принял это значение")).length > 0,
    reset() {
      chosen.clear();
      chips.forEach((c) => { c.firstChild.checked = false; });
      Object.values(inputs).forEach((i) => { i.value = ""; });
      validate();
    },
  };
}
