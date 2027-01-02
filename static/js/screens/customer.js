// One customer: name, phone, all orders, edit and delete.

import { api } from "../api.js";
import { askFirst, el, heading, icon, loadInto, notice } from "../dom.js";
import { hasOtherLetters, phoneIsFine } from "../draft.js";
import { makeForm, textField } from "../form.js";
import { errorText, t } from "../i18n.js";
import { day, orderRow } from "../records.js";
import { go, session } from "../session.js";

export function customerScreen(id) {
  const title = heading(t("customer.title"));
  return loadInto(title, async (content) => {
    const customer = await api("GET", `/customers/${id}`);
    title.textContent = customer.name;
    const details = el("div");
    showDetails(customer, details, title);
    content.replaceChildren(el("div", { class: "home-grid" },
      el("section", { class: "card" }, details),
      el("section", { class: "card", "aria-labelledby": "orders-title" },
        el("h2", { id: "orders-title" }, t("customer.orders")),
        customer.orders.length
          ? el("ul", { class: "list" }, customer.orders.map((order) => orderRow(order, day(order.order_date), { status: true })))
          : el("p", { class: "empty" }, t("home.no_orders_yet")))));
  });
}

function showDetails(customer, place, title) {
  const problem = el("div");
  const remove = el("button", { type: "button", class: "danger", onclick: async () => {
    const text = t("customer.delete_ask", { name: customer.name, count: customer.orders.length });
    if (!await askFirst(text, t("customer.delete"), "danger")) return;
    remove.disabled = true;
    try {
      await api("DELETE", `/customers/${customer.id}`);
      session.message = ["customer.deleted", "good"];
      go("home", { replace: true });
    } catch (error) {
      problem.replaceChildren(notice(errorText(error)));
      remove.disabled = false;
    }
  } }, icon("remove"), t("customer.delete"));

  place.replaceChildren(
    el("p", {}, customer.phone ? el("a", { class: "link", href: `tel:${customer.phone}` }, customer.phone) : t("customer.no_phone")),
    el("p", {}, el("a", { class: "button main", href: `#/new/${customer.id}` }, icon("type"), t("customer.new_order"))),
    problem,
    el("div", { class: "buttons" },
      el("button", { type: "button", onclick: () => showEdit(customer, place, title) }, t("customer.edit")), remove));
}

function showEdit(customer, place, title) {
  const latin = textField("name_latin", t("form.name_latin"), {
    value: customer.name_latin, maxlength: 100, autocomplete: "off", hint: t("form.name_latin_hint"),
  });
  const name = textField("name", t("form.name"), {
    value: customer.name, maxlength: 100, autocomplete: "off",
    oninput: (event) => { latin.hidden = !hasOtherLetters(event.target.value); },
  });
  latin.hidden = !hasOtherLetters(customer.name);
  const phone = textField("phone", t("form.phone"), {
    type: "tel", value: customer.phone ?? "", maxlength: 30, autocomplete: "off", hint: t("common.optional"),
  });
  place.replaceChildren(makeForm({
    fields: [name, latin, phone],
    button: t("customer.save"),
    check: (values) => ({
      ...(!values.name.trim() && { name: t("invalid.customer_name") }),
      ...(!phoneIsFine(values.phone) && { phone: t("invalid.phone") }),
    }),
    submit: async (values) => {
      // An old English spelling must not stay behind when the name is now in English letters.
      if (!hasOtherLetters(values.name)) values.name_latin = "";
      Object.assign(customer, await api("PUT", `/customers/${customer.id}`, values));
      title.textContent = customer.name;
      showDetails(customer, place, title);
      place.prepend(notice(t("customer.saved"), "good"));
    },
  }), el("button", { type: "button", class: "below", onclick: () => showDetails(customer, place, title) }, t("common.cancel")));
  place.querySelector("input").focus();
}
