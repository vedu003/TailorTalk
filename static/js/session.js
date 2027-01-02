// Who is logged in, and which screen is open. All of it is forgotten when the page closes:
// the login itself is in cookies that this code cannot read.

import { api } from "./api.js";
import { setLanguage } from "./i18n.js";

export const session = {
  loggedIn: false,
  profile: null, // null while the settings have never been saved
  resetToken: null, // from the link in the password reset email
  message: null, // [key, "good" or "bad"], shown once on the next screen
};

/** Finds out who is logged in. Fails only if the server cannot tell. */
export async function loadSession() {
  try {
    await useProfile(await api("GET", "/profile"));
    session.loggedIn = true;
  } catch (error) {
    if (error.code !== "profile_missing" && error.code !== "not_logged_in") throw error;
    session.loggedIn = error.code === "profile_missing";
    session.profile = null;
  }
}

export async function useProfile(profile) {
  session.profile = profile;
  await setLanguage(profile.ui_language);
}

export function forgetSession() {
  session.loggedIn = false;
  session.profile = null;
}

const PUBLIC = ["login", "signup", "forgot"];
const PRIVATE = ["home", "orders", "settings", "new", "speak", "check"];
const ABOUT_ONE = ["order", "edit", "customer"]; // these need the id of a record
const ID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

/** The screen that may really be shown when this one is asked for, such as "home" or "order/<id>". */
export function allowedScreen(wanted, { loggedIn, profile, resetToken }) {
  if (wanted === "reset" && resetToken) return "reset";
  if (!loggedIn) return PUBLIC.includes(wanted) ? wanted : "login";
  if (!profile) return "settings"; // first setup
  const [name, id] = wanted.split("/");
  if (ID.test(id) && wanted === `${name}/${id}` && [...ABOUT_ONE, "new"].includes(name)) return wanted;
  return PRIVATE.includes(wanted) ? wanted : "home";
}

/** Opens a screen, such as go("home"). Opening the current one shows it afresh.
 *  With replace, the back button does not return to the screen that is left. */
export function go(name, { replace = false } = {}) {
  if (location.hash === `#/${name}`) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else if (replace) location.replace(`#/${name}`);
  else location.hash = `#/${name}`;
}
