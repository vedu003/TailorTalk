// Starts the page and shows one screen at a time. The address after # says which one.

import { whenLoggedOut } from "./api.js";
import { el, icon, notice, retryNotice } from "./dom.js";
import { errorText, language, languages, setLanguage, startLanguages, t } from "./i18n.js";
import { customerScreen } from "./screens/customer.js";
import { homeScreen } from "./screens/home.js";
import { forgotScreen, loginScreen, resetScreen, signupScreen } from "./screens/login.js";
import { orderScreen } from "./screens/order.js";
import { ordersScreen } from "./screens/orders.js";
import { checkScreen, editOrderScreen, newOrderScreen } from "./screens/order_form.js";
import { settingsScreen } from "./screens/settings.js";
import { speakScreen } from "./screens/speak.js";
import { allowedScreen, forgetSession, go, loadSession, session } from "./session.js";

const SCREENS = {
  login: loginScreen,
  signup: signupScreen,
  forgot: forgotScreen,
  reset: resetScreen,
  home: homeScreen,
  orders: ordersScreen,
  settings: settingsScreen,
  speak: speakScreen,
  check: checkScreen,
  new: newOrderScreen,
  edit: editOrderScreen,
  order: orderScreen,
  customer: customerScreen,
};

const top = document.getElementById("top");
const screen = document.getElementById("screen");

function languagePicker() {
  const picker = el("select", { "aria-label": t("settings.ui_language"), value: language() },
    Object.entries(languages).map(([code, { name }]) => el("option", { value: code, lang: code }, name)));
  picker.addEventListener("change", async () => {
    await setLanguage(picker.value);
    show();
  });
  return picker;
}

/** The name on a sewn label, with a button as its "o". Screen readers get the plain name.
 *  It opens Home, or the login screen for someone who is not logged in. */
const brand = () => el("a", { class: "logo", href: session.loggedIn ? "#/home" : "#/login" },
  el("span", { class: "brand", role: "img", "aria-label": "TailorTalk" }, "Tail", icon("button"), "rTalk"));

function drawTop(open) {
  const link = (name) => el("a", { href: `#/${name}`, "aria-current": name === open ? "page" : null },
    icon(name), el("span", {}, t(`${name}.title`)));
  top.replaceChildren(el("div", { class: "inside" },
    brand(),
    session.loggedIn
      ? session.profile && el("nav", { "aria-label": t("common.menu") }, link("home"), link("orders"), link("settings"))
      : languagePicker()));
}

function show({ focus = true } = {}) {
  const wanted = location.hash.slice(2);
  const allowed = allowedScreen(wanted, session);
  if (allowed !== wanted) history.replaceState(null, "", `#/${allowed}`);
  const [name, id] = allowed.split("/");
  drawTop(name);
  screen.className = name;
  screen.replaceChildren(SCREENS[name](id));
  if (session.message) {
    const [key, kind] = session.message;
    session.message = null;
    screen.querySelector("h1").after(notice(t(key), kind));
  }
  const title = screen.querySelector("h1");
  document.title = `${title.textContent} - TailorTalk`;
  window.scrollTo(0, 0);
  if (focus) title.focus({ preventScroll: true });
}

/** Links in Supabase's emails open this page with their result after the #. */
function readEmailLink() {
  const link = new URLSearchParams(location.hash.slice(1));
  if (!link.has("access_token") && !link.has("error")) return;
  let next = "login";
  if (link.has("error")) {
    session.message = ["error.reset_link_expired", "bad"];
    next = "forgot";
  } else if (link.get("type") === "recovery") {
    session.resetToken = link.get("access_token");
    next = "reset";
  } else {
    session.message = ["login.email_confirmed", "good"];
  }
  // The link works like a password, so it must not stay in the address or the history.
  history.replaceState(null, "", `#/${next}`);
}

async function openSession() {
  screen.replaceChildren(el("p", { class: "content alone", role: "status" }, t("common.loading")));
  try {
    await loadSession();
  } catch (error) {
    screen.replaceChildren(el("div", { class: "content alone" }, retryNotice(errorText(error), openSession)));
    return;
  }
  show({ focus: false });
}

whenLoggedOut(() => {
  if (!session.loggedIn) return;
  forgetSession();
  session.message = ["login.again", "bad"];
  go("login");
});

window.addEventListener("hashchange", () => {
  readEmailLink();
  show();
});

try {
  readEmailLink();
  await startLanguages();
  await openSession();
} catch {
  document.getElementById("start-problem").hidden = false;
}
