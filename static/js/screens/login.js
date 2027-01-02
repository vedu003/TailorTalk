// Log in, sign up, forgotten password, and choosing a new password.

import { api } from "../api.js";
import { art, el, heading, notice } from "../dom.js";
import { makeForm, passwordField, textField } from "../form.js";
import { t } from "../i18n.js";
import { forgetSession, go, loadSession, session } from "../session.js";
import { dropAllDrafts } from "../storage.js";

/** The card of these screens, on the coloured sheet with a drawing. */
const entrance = (card, drawing = "login") => el("div", { class: "entrance" }, card, art(drawing));

let typedEmail = ""; // kept when moving between these screens

const emailField = () => textField("email", t("login.email"), {
  type: "email", autocomplete: "username", inputmode: "email", autocapitalize: "none",
  maxlength: 254, value: typedEmail, oninput: (event) => { typedEmail = event.target.value; },
});
const newPasswordField = () => passwordField("password", t("login.new_password"), {
  autocomplete: "new-password", hint: t("login.password_hint"),
});
const link = (name, text) => el("a", { class: "link", href: `#/${name}` }, text);

function check({ email, password }, minimum = 1) {
  const errors = {};
  if (email !== undefined && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) errors.email = t("invalid.email");
  if (password !== undefined && password.length < minimum) {
    errors.password = t(minimum === 1 ? "invalid.empty" : "invalid.password");
  }
  return errors;
}

async function enter() {
  await loadSession();
  typedEmail = "";
  go(session.profile ? "home" : "settings");
}

export function loginScreen() {
  return entrance(el("section", { class: "card" }, heading(t("login.title")),
    makeForm({
      fields: [emailField(), passwordField("password", t("login.password"), { autocomplete: "current-password" })],
      button: t("login.title"),
      check,
      submit: async (values) => {
        await api("POST", "/auth/login", values);
        await enter();
      },
    }),
    el("p", {}, link("forgot", t("forgot.title"))),
    el("p", {}, t("login.new_here"), " ", link("signup", t("signup.title")))));
}

export function signupScreen() {
  const card = el("section", { class: "card" }, heading(t("signup.title")),
    makeForm({
      fields: [emailField(), newPasswordField()],
      button: t("signup.title"),
      check: (values) => check(values, 8),
      submit: async (values) => {
        const { status } = await api("POST", "/auth/signup", values);
        if (status === "logged_in") await enter();
        else showEmailSent(card, t("signup.confirm_email"));
      },
    }),
    el("p", {}, t("signup.have_account"), " ", link("login", t("login.title"))));
  return entrance(card, "signup");
}

export function forgotScreen() {
  const card = el("section", { class: "card" }, heading(t("forgot.title")),
    el("p", {}, t("forgot.explain")),
    makeForm({
      fields: [emailField()],
      button: t("forgot.send"),
      check,
      submit: async (values) => {
        await api("POST", "/auth/forgot-password", values);
        showEmailSent(card, t("forgot.sent"));
      },
    }),
    el("p", {}, link("login", t("common.back_to_login"))));
  return entrance(card);
}

function showEmailSent(card, text) {
  const title = heading(t("login.check_email"));
  card.replaceChildren(title, notice(text, "good"), el("p", {}, link("login", t("common.back_to_login"))));
  title.focus();
}

export function resetScreen() {
  return entrance(el("section", { class: "card" }, heading(t("reset.title")),
    makeForm({
      fields: [newPasswordField()],
      button: t("reset.save"),
      check: (values) => check(values, 8),
      submit: async ({ password }) => {
        try {
          await api("POST", "/auth/reset-password", { access_token: session.resetToken, password });
        } catch (error) {
          if (error.code !== "reset_link_expired") throw error;
          session.resetToken = null;
          session.message = ["error.reset_link_expired", "bad"];
          go("forgot");
          return;
        }
        session.resetToken = null;
        dropAllDrafts();
        forgetSession(); // the server has logged out every phone
        session.message = ["reset.done", "good"];
        go("login");
      },
    })));
}
