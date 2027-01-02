// One saved order: all its details, its status, edit and delete.

import { api } from "../api.js";
import { askFirst, el, heading, icon, loadInto, notice } from "../dom.js";
import { choiceField } from "../form.js";
import { errorText, t } from "../i18n.js";
import { loadOrder, photosPart } from "../photos.js";
import { day, dueLines, garmentIcon, garmentText, sizeName, sizeText } from "../records.js";
import { go, session } from "../session.js";

const STATUSES = ["pending", "ready", "delivered", "cancelled"];

export function orderScreen(id) {
  const title = heading(t("order.title"));
  return loadInto(title, async (content) => {
    const { order, lostPhotos } = await loadOrder(id);
    title.textContent = order.customer.name;
    const due = el("div", { class: "due-now" });
    const drawDue = () => due.replaceChildren(...dueLines(order).filter(Boolean));
    drawDue();
    content.replaceChildren(
      lostPhotos ? notice(t("photo.no_place")) : "",
      el("section", { class: "card" },
        el("p", {}, el("a", { class: "link", href: `#/customer/${order.customer.id}` }, t("order.see_customer"))),
        order.customer.phone ? el("p", {}, el("a", { class: "link", href: `tel:${order.customer.phone}` }, order.customer.phone)) : null,
        facts([[t("form.order_date"), day(order.order_date)], [t("form.delivery_date"), due]]),
        statusPart(order, drawDue)),
      el("div", { class: "cards" }, order.items.map((item) => itemCard(item, id))),
      el("div", { class: "buttons" },
        el("a", { class: "button", href: `#/edit/${id}` }, icon("type"), t("order.edit")),
        deletePart(order)));
  });
}

const facts = (pairs) => el("dl", { class: "facts" },
  pairs.filter(([, value]) => value).map(([name, value]) => el("div", {}, el("dt", {}, name), el("dd", {}, value))));

function statusPart(order, changed) {
  const problem = el("div", { "aria-live": "polite" });
  const box = choiceField("status", t("order.status"), STATUSES.map((status) => [status, t(`status.${status}`)]), order.status);
  box.addEventListener("change", async (event) => {
    box.disabled = true;
    problem.replaceChildren();
    try {
      ({ status: order.status } = await api("PATCH", `/orders/${order.id}/status`, { status: event.target.value }));
      problem.replaceChildren(notice(t("order.status_saved"), "good"));
      changed();
    } catch (error) {
      problem.replaceChildren(notice(errorText(error)));
    }
    box.querySelector(`[value=${order.status}]`).checked = true; // what is really saved
    box.disabled = false;
  });
  return el("div", {}, box, problem);
}

function itemCard(item, orderId) {
  const { fabric } = item;
  return el("section", { class: "card" },
    el("div", { class: "card-top" }, garmentIcon(item), el("h2", {}, garmentText(item))),
    item.size_group === "child" ? el("p", {}, t("form.child")) : null,
    item.measurements.length
      ? facts(item.measurements.map((size) => [sizeName(size), sizeText(size)]))
      : el("p", { class: "empty" }, t("order.no_sizes")),
    fabric ? el("h3", {}, t("fabric.title")) : null,
    fabric ? facts([
      [t("fabric.type"), fabric.type], [t("fabric.colour"), fabric.colour],
      [t("fabric.length"), fabric.length && `${fabric.length} ${t(`unit.${fabric.length_unit}`)}`],
      [t("fabric.price"), fabric.price],
      [t("fabric.source"), fabric.source && t(`fabric.source_${fabric.source}`)],
    ]) : null,
    item.design_note ? el("h3", {}, t("form.note")) : null,
    item.design_note ? el("p", { class: "note" }, item.design_note) : null,
    photosPart(item, orderId));
}

function deletePart(order) {
  const problem = el("div");
  const button = el("button", { type: "button", class: "danger", onclick: async () => {
    const text = t("order.delete_ask", {
      name: order.customer.name, date: day(order.order_date), garments: order.items.map(garmentText).join(", "),
    });
    if (!await askFirst(text, t("order.delete"), "danger")) return;
    button.disabled = true;
    try {
      await api("DELETE", `/orders/${order.id}`);
      session.message = ["order.deleted", "good"];
      go(`customer/${order.customer.id}`, { replace: true });
    } catch (error) {
      problem.replaceChildren(notice(errorText(error)));
      button.disabled = false;
    }
  } }, icon("remove"), t("order.delete"));
  return el("div", {}, problem, button);
}
