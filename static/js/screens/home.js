// Home: start an order, find a customer, and see which orders are due.

import { api } from "../api.js";
import { el, heading, icon, retryNotice } from "../dom.js";
import { errorText, t } from "../i18n.js";
import { customerLines, orderRow } from "../records.js";
import { session } from "../session.js";

const FIRST_ORDERS = 12;
const TYPING_PAUSE = 300; // milliseconds without typing before a search starts

export function homeScreen() {
  return el("div", {},
    heading(session.profile.shop_name || session.profile.name),
    el("div", { class: "home-grid" },
      el("div", {}, startOrder(), searchCustomers()),
      dueOrders()));
}

function startOrder() {
  return el("div", { class: "start" },
    el("button", { type: "button", class: "main speak", disabled: true }, // switched on in Phase 2
      icon("mic"), el("span", {}, t("home.speak"), el("small", {}, t("home.coming_soon")))),
    el("a", { class: "button main", href: "#/new" }, icon("type"), t("home.type")));
}

function searchCustomers() {
  const results = el("div", { "aria-live": "polite" });
  let timer = null;
  let newest = 0; // an older, slower answer must not replace a newer one

  async function search(text) {
    const mine = ++newest;
    if (!text) {
      results.replaceChildren();
      return;
    }
    let content;
    try {
      const found = await api("GET", `/customers?q=${encodeURIComponent(text)}`);
      content = found.length
        ? el("ul", { class: "list" }, found.map(customerRow))
        : el("p", { class: "empty" }, t("home.nobody_found"));
    } catch (error) {
      content = retryNotice(errorText(error), () => search(text));
    }
    if (mine === newest) results.replaceChildren(content);
  }

  const input = el("input", {
    type: "search", id: "search", maxlength: 100, autocomplete: "off", enterkeyhint: "search",
  });
  const start = (pause) => {
    clearTimeout(timer);
    timer = setTimeout(() => search(input.value.trim()), pause);
  };
  input.addEventListener("input", () => start(TYPING_PAUSE));
  const form = el("form", { role: "search", class: "card" },
    el("div", { class: "field" }, el("label", { for: "search" }, t("home.search")), input), results);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    start(0);
  });
  return form;
}

const customerRow = (customer) =>
  el("li", {}, el("a", { class: "row", href: `#/customer/${customer.id}` }, customerLines(customer)));

const dueRow = (order) => orderRow(order, order.customer.name);

function dueOrders() {
  const content = el("div", {}, el("p", { class: "empty" }, t("common.loading")));

  async function load() {
    try {
      const orders = await api("GET", "/orders?status=pending"); // the server puts overdue ones first
      if (!orders.length) {
        content.replaceChildren(el("p", { class: "empty" }, t("home.nothing_due")));
        return;
      }
      const list = el("ul", { class: "list" }, orders.slice(0, FIRST_ORDERS).map(dueRow));
      const more = orders.length > FIRST_ORDERS
        ? el("button", { type: "button" }, t("home.show_all", { count: orders.length })) : null;
      more?.addEventListener("click", () => {
        list.append(...orders.slice(FIRST_ORDERS).map(dueRow));
        more.remove();
      });
      content.replaceChildren(...[list, more].filter(Boolean));
    } catch (error) {
      content.replaceChildren(retryNotice(errorText(error), load));
    }
  }

  load();
  return el("section", { class: "card", "aria-labelledby": "due-title" },
    el("h2", { id: "due-title" }, t("home.due_title")), content);
}
