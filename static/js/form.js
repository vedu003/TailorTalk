// Form fields with a label, a hint and an error message, and the sending of a form.

import { el, icon, notice } from "./dom.js";
import { errorText, hasText, t } from "./i18n.js";

export function field(name, label, input, hint) {
  input.id = `field-${name}`;
  input.name = name;
  input.setAttribute("aria-describedby", `hint-${name} error-${name}`);
  return el("div", { class: "field", "data-field": name },
    el("label", { for: input.id }, label),
    input,
    el("p", { class: "hint", id: `hint-${name}` }, hint ?? ""),
    el("p", { class: "field-error", id: `error-${name}` }));
}

export function textField(name, label, { hint, ...attributes } = {}) {
  return field(name, label, el("input", { type: "text", ...attributes }), hint);
}

export function passwordField(name, label, { hint, ...attributes } = {}) {
  const input = el("input", { type: "password", maxlength: 72, ...attributes });
  const button = el("button", { type: "button", class: "eye" });
  const draw = () => {
    const hidden = input.type === "password";
    button.replaceChildren(icon(hidden ? "eye" : "eye-off"));
    button.setAttribute("aria-label", t(hidden ? "login.show_password" : "login.hide_password"));
  };
  draw();
  button.addEventListener("click", () => {
    input.type = input.type === "password" ? "text" : "password";
    draw();
  });
  const box = field(name, label, input, hint);
  const row = el("div", { class: "password" });
  input.replaceWith(row);
  row.append(input, button);
  return box;
}

/** options: [[value, text], ...] */
export function selectField(name, label, options, value, hint) {
  const select = el("select", { value }, options.map(([code, text]) => el("option", { value: code }, text)));
  return field(name, label, select, hint);
}

/** A few large buttons, of which one is chosen. */
export function choiceField(name, label, options, value, hint) {
  return el("fieldset", { class: "field", "data-field": name, "aria-describedby": `hint-${name}` },
    el("legend", {}, label),
    el("div", { class: "choices" }, options.map(([code, text]) =>
      el("label", {}, el("input", { type: "radio", name, value: code, checked: code === value }),
        el("span", {}, text)))),
    el("p", { class: "hint", id: `hint-${name}` }, hint ?? ""));
}

export function makeForm({ fields, button, check = () => ({}), submit }) {
  const messages = el("div");
  const send = el("button", { type: "submit", class: "main" }, button);
  const form = el("form", { novalidate: true }, messages, fields, send);

  function showErrors(errors) {
    for (const box of form.querySelectorAll("[data-field]")) {
      const text = errors[box.dataset.field] ?? "";
      const place = box.querySelector(".field-error");
      if (place) place.textContent = text;
      const input = box.querySelector("input, select");
      if (text) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
    }
    form.querySelector("[aria-invalid]")?.focus();
  }

  function showFailure(error) {
    const marked = {};
    if (error.code === "invalid_fields") {
      for (const name of Object.keys(error.fields)) {
        if (form.elements[name] && hasText(`invalid.${name}`)) marked[name] = t(`invalid.${name}`);
      }
    }
    if (Object.keys(marked).length) showErrors(marked);
    else messages.replaceChildren(notice(errorText(error)));
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (send.disabled) return;
    messages.replaceChildren();
    const values = Object.fromEntries(new FormData(form));
    const errors = check(values);
    showErrors(errors);
    if (Object.keys(errors).length) return;
    send.disabled = true;
    send.textContent = t("common.wait");
    try {
      await submit(values);
    } catch (error) {
      showFailure(error);
    } finally {
      send.disabled = false;
      send.textContent = button;
    }
  });
  return form;
}
