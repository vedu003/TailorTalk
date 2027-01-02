// Builds the page. Text is always added as plain text, never as HTML, because customers' names
// and notes can contain anything.

import { errorText, t } from "./i18n.js";

/** el("p", { class: "hint", onclick: action }, "text", otherElement) */
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  node.append(...children.flat().filter((child) => child !== null && child !== undefined));
  for (const [name, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (name === "value") node.value = value;
    else node.setAttribute(name, value === true ? "" : value);
  }
  return node;
}

function drawing(kind, file, names) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  for (const name of names) {
    const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
    use.setAttribute("href", `/static/${file}#${name}`);
    use.setAttribute("class", name);
    svg.append(use);
  }
  svg.setAttribute("class", kind);
  svg.setAttribute("aria-hidden", "true");
  return svg;
}

export const icon = (name) => drawing("icon", "icons.svg", [name]);

// The parts of each large drawing, from back to front. They are in art.svg, and app.css moves some of them.
const ART = {
  home: ["scene", "button", "scissors"],
  login: ["machine", "stitches", "needle", "wheel", "button"],
  signup: ["story", "wave-a", "wave-b", "shirt", "tape", "tick-a", "tick-b", "tick-c"],
};

export function art(name) {
  const svg = drawing(`art ${name}-art`, "art.svg", ART[name]);
  svg.setAttribute("viewBox", "0 0 580 420");
  return svg;
}

export function notice(text, kind = "bad") {
  return el("p", { class: `notice ${kind}`, role: kind === "bad" ? "alert" : "status" },
    icon(kind === "bad" ? "alert" : "done"), el("span", {}, text));
}

/** The heading of a screen. It takes the focus, so that screen readers announce a new screen. */
export const heading = (text) => el("h1", { tabindex: "-1" }, text);

/** The coloured sheet at the top of a screen, with its heading. The first card below lies over its edge. */
export const hero = (title, ...more) => el("div", { class: "hero" }, el("div", { class: "in" }, title, ...more));

/** A message with a "Try again" button. */
export const retryNotice = (text, action) =>
  el("div", {}, notice(text), el("button", { type: "button", onclick: action }, t("common.retry")));

/** A screen whose content must be loaded first. load(content) fills it in. */
export function loadInto(title, load) {
  const content = el("div", { class: "content" });
  const start = async () => {
    content.replaceChildren(el("p", { class: "card empty", role: "status" }, t("common.loading")));
    try {
      await load(content);
    } catch (error) {
      if (!error.code) console.error(error); // a mistake in our own code, not an answer of the server
      const gone = error.code === "not_found";
      content.replaceChildren(el("div", { class: "card" }, gone ? notice(errorText(error)) : retryNotice(errorText(error), start)));
    }
  };
  start();
  return el("div", {}, hero(title), content);
}

/** Asks before something that cannot be undone. Gives true only if the tailor taps the button. */
export function askFirst(text, button, kind = "main") {
  return new Promise((resolve) => {
    const dialog = el("dialog", { "aria-label": button }, el("p", {}, text), el("div", { class: "buttons" },
      el("button", { type: "button", onclick: () => dialog.close() }, t("common.cancel")),
      el("button", { type: "button", class: kind, onclick: () => dialog.close("yes") }, button)));
    dialog.addEventListener("close", () => {
      dialog.remove();
      resolve(dialog.returnValue === "yes");
    });
    document.getElementById("screen").append(dialog);
    dialog.showModal();
  });
}
