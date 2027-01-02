// Orders: every saved order, newest first and under its month, loaded in parts. The list can be
// limited to one status, and to customers with a name or phone.

import { api } from "../api.js";
import { showMonth } from "../dates.js";
import { el, heading, hero, retryNotice } from "../dom.js";
import { choiceField, field } from "../form.js";
import { errorText, locale, t } from "../i18n.js";
import { orderRow } from "../records.js";
import { session } from "../session.js";

const AT_ONCE = 30;
const TYPING_PAUSE = 300; // milliseconds without typing before a search starts
const STATUSES = ["pending", "ready", "delivered", "cancelled"];
// Kept while the page is open, so that coming back from an order shows the same list. Only for its own tailor.
let kept = { owner: null };

export function ordersScreen() {
  const owner = session.profile.id;
  if (kept.owner !== owner) kept = { owner, status: "all", text: "" };
  const place = el("div", {}, el("p", { class: "empty", role: "status" }, t("common.loading")));
  let newest = 0; // an older, slower answer must not replace a newer one

  /** Gives a function that loads the part of the list that starts at offset. */
  function asker() {
    const filters = { newest: true, limit: AT_ONCE + 1 }; // one more than is shown, to know whether there are more
    if (kept.status !== "all") filters.status = kept.status;
    if (kept.text) filters.q = kept.text;
    return (offset) => api("GET", `/orders?${new URLSearchParams({ ...filters, offset })}`);
  }

  async function load() {
    const mine = ++newest;
    const ask = asker();
    place.setAttribute("aria-busy", "true"); // shown pale, because it is the old list
    let content;
    try {
      const orders = await ask(0);
      const empty = kept.status === "all" && !kept.text ? "home.no_orders_yet" : "orders.none";
      content = orders.length ? list(orders, ask) : [el("p", { class: "empty", role: "status" }, t(empty))];
    } catch (error) {
      content = [retryNotice(errorText(error), load)];
    }
    if (mine !== newest) return;
    place.removeAttribute("aria-busy");
    place.replaceChildren(...content);
  }

  function list(orders, ask) {
    const months = el("div");
    const shown = new Set();
    let month = null;
    let rows = null;
    /** Adds the orders under their months, and gives the first new row. */
    function add(part) {
      let first = null;
      for (const order of part.slice(0, AT_ONCE)) {
        if (shown.has(order.id)) continue; // it moved down because a new order was saved meanwhile
        shown.add(order.id);
        if (order.order_date.slice(0, 7) !== month) {
          month = order.order_date.slice(0, 7);
          rows = el("ul", { class: "list tiles" });
          const title = el("h2", { id: `month-${month}` }, showMonth(order.order_date, locale()));
          months.append(el("section", { class: "month", "aria-labelledby": title.id }, title, rows));
        }
        const row = orderRow(order, order.customer.name, { status: true, taken: true });
        rows.append(row);
        first ??= row;
      }
      return first;
    }

    add(orders);
    const problem = el("div");
    let loaded = AT_ONCE;
    const more = el("button", { type: "button", hidden: orders.length <= AT_ONCE }, t("orders.more"));
    more.addEventListener("click", async () => {
      more.disabled = true;
      problem.replaceChildren();
      try {
        const next = await ask(loaded);
        loaded += AT_ONCE;
        const first = add(next);
        more.hidden = next.length <= AT_ONCE;
        if (more.hidden) first?.querySelector("a").focus({ preventScroll: true });
      } catch (error) {
        problem.replaceChildren(retryNotice(errorText(error), () => more.click()));
      }
      more.disabled = false;
    });
    return [months, problem, more];
  }

  const input = el("input", { type: "search", maxlength: 100, autocomplete: "off", enterkeyhint: "search", value: kept.text });
  let timer = null;
  const search = (pause) => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const text = input.value.trim();
      if (text === kept.text || !place.isConnected) return;
      kept.text = text;
      load();
    }, pause);
  };
  input.addEventListener("input", () => search(TYPING_PAUSE));
  const filter = choiceField("show", t("orders.show"),
    [["all", t("orders.all")], ...STATUSES.map((status) => [status, t(`status.${status}`)])], kept.status);
  filter.addEventListener("change", (event) => {
    kept.status = event.target.value;
    load();
  });
  const form = el("form", { role: "search", class: "card" }, field("order-search", t("orders.search"), input), filter);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    search(0);
  });
  load();
  return el("div", {}, hero(heading(t("orders.title"))), el("div", { class: "content" }, form, place));
}
