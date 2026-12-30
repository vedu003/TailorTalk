// Screen texts. Every text comes from static/i18n/<language>.json.
// To add a language: add its file, and one line in static/i18n/languages.json.

const REMEMBERED = "tt_language"; // so that the login page also opens in the tailor's language

export let languages = {}; // code -> { name, locale, dir }
let english = {};
let texts = {};
let current = "en";

async function load(name) {
  const response = await fetch(`/static/i18n/${name}.json`);
  if (!response.ok) throw new Error(`no texts: ${name}`);
  return response.json();
}

function remembered() {
  try {
    return localStorage.getItem(REMEMBERED);
  } catch {
    return null; // some private windows forbid this
  }
}

export async function startLanguages() {
  [languages, english] = await Promise.all([load("languages"), load("en")]);
  const wanted = [remembered(), ...navigator.languages.map((tag) => tag.split("-")[0])];
  await setLanguage(wanted.find((code) => code in languages) ?? "en");
}

export async function setLanguage(code) {
  current = code in languages ? code : "en";
  try {
    texts = current === "en" ? english : await load(current);
  } catch {
    current = "en"; // better English than an empty screen
    texts = english;
  }
  document.documentElement.lang = current;
  document.documentElement.dir = languages[current].dir;
  try {
    localStorage.setItem(REMEMBERED, current);
  } catch { /* not remembered, and nothing else is lost */ }
}

export const language = () => current;
export const locale = () => languages[current].locale;
/** The name of a language, written in another: languageIn("en", "hi") is "Hindi". */
export const languageIn = (written, code) => new Intl.DisplayNames(written, { type: "language" }).of(code);
export const hasText = (key) => key in english;

/** The text for a key. {name} in the text is replaced by values.name. */
export function t(key, values = {}) {
  const text = texts[key] || english[key] || key;
  return text.replace(/\{(\w+)\}/g, (whole, name) => values[name] ?? whole);
}

export function errorText(error) {
  const key = `error.${error.code}`;
  return t(hasText(key) ? key : "error.server_error");
}
