// The tailor's settings. Also the first screen after signing up.

import { api } from "../api.js";
import { deviceTimezone } from "../dates.js";
import { el, heading, hero, icon, notice } from "../dom.js";
import { choiceField, makeForm, selectField, textField } from "../form.js";
import { errorText, language, languageIn, languages, locale, t } from "../i18n.js";
import { forgetSession, go, session, useProfile } from "../session.js";
import { dropAllDrafts } from "../storage.js";

// Languages that the speech reader (Whisper) knows and that tailors here are likely to speak.
const SPEECH = ["hi", "en", "gu", "mr", "pa", "bn", "ta", "te", "kn", "ml", "ur", "ne", "as", "sd"];

function languageName(code) {
  const own = languageIn(code, code);
  const known = languageIn(locale(), code);
  return own === known ? own : `${own} (${known})`;
}

export function settingsScreen() {
  const first = !session.profile;
  const saved = session.profile ?? {
    name: "", shop_name: "", default_unit: "in", ui_language: language(), speech_language: "auto",
    timezone: deviceTimezone(),
  };
  const speech = [...new Set([...SPEECH, saved.speech_language])].filter((code) => code !== "auto");
  const timezones = [...new Set([saved.timezone, deviceTimezone()])];

  const title = hero(heading(t(first ? "settings.first_title" : "settings.title")),
    first ? el("p", {}, t("settings.first_explain")) : null);
  return el("div", {}, title, el("div", { class: "content" }, el("section", { class: "card wide" },
    makeForm({
      fields: [el("div", { class: "columns" },
        textField("name", t("settings.name"), { value: saved.name, maxlength: 100, autocomplete: "name" }),
        textField("shop_name", t("settings.shop_name"), {
          value: saved.shop_name, maxlength: 100, autocomplete: "organization", hint: t("common.optional"),
        }),
        choiceField("default_unit", t("settings.default_unit"),
          [["in", t("unit.in")], ["cm", t("unit.cm")]], saved.default_unit, t("settings.default_unit_hint")),
        selectField("ui_language", t("settings.ui_language"),
          Object.entries(languages).map(([code, { name }]) => [code, name]),
          saved.ui_language in languages ? saved.ui_language : "en"),
        selectField("speech_language", t("settings.speech_language"),
          [["auto", t("settings.speech_auto")], ...speech.map((code) => [code, languageName(code)])],
          saved.speech_language, t("settings.speech_hint")),
        selectField("timezone", t("settings.timezone"),
          timezones.map((zone) => [zone, zone.replaceAll("_", " ")]), saved.timezone, t("settings.timezone_hint")))],
      button: t("settings.save"),
      check: ({ name }) => (name.trim() ? {} : { name: t("invalid.name") }),
      submit: async (values) => {
        await useProfile(await api("PUT", "/profile", values));
        if (!first) session.message = ["settings.saved", "good"];
        go(first ? "home" : "settings");
      },
    }),
    logoutPart())));
}

function logoutPart() {
  const problem = el("div");
  const button = el("button", { type: "button" }, icon("logout"), t("settings.log_out"));
  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await api("POST", "/auth/logout");
      dropAllDrafts();
      forgetSession();
      go("login");
    } catch (error) {
      problem.replaceChildren(notice(errorText(error))); // still logged in, so say so
      button.disabled = false;
    }
  });
  return el("div", { class: "logout" }, problem, button);
}
