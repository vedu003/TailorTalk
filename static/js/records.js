// How customers, garments, sizes and orders are written on every screen.

import { dueWhen, showDate, todayIn } from "./dates.js";
import { el, icon } from "./dom.js";
import { hasText, locale, t } from "./i18n.js";
import { nearestEighth } from "./numbers.js";
import { session } from "./session.js";

export const today = () => todayIn(session.profile.timezone);
export const day = (date) => showDate(date, today(), locale());

export const sizeName = ({ key, label }) => (hasText(`measurement.${key}`) ? t(`measurement.${key}`) : label || key);

export function garmentText({ garment, garment_name: spoken, quantity = 1 }) {
  const name = hasText(`garment.${garment}`) ? t(`garment.${garment}`) : spoken || garment;
  return quantity > 1 ? `${name} × ${quantity}` : name;
}

const GARMENT_ICONS = ["shirt", "pant"]; // in icons.svg. Every other garment gets a hanger
export const garmentIcon = ({ garment }) =>
  el("span", { class: "swatch" }, icon(GARMENT_ICONS.includes(garment) ? garment : "hanger"));

/** " (15⅜)" for 15.38 inches, or nothing. "≈" when it lies between two eighths. */
export function eighths(value, unit) {
  const near = unit === "in" ? nearestEighth(value) : null;
  return near ? ` (${near.exact ? "" : "≈ "}${near.text})` : "";
}

export const sizeText = ({ value, unit }) => `${value} ${t(`unit.short_${unit}`)}${eighths(value, unit)}`;

export function customerLines({ name, phone, last_order_date: last }) {
  return [
    el("strong", {}, name),
    phone ? el("bdi", { class: "phone" }, phone) : null,
    el("span", { class: "hint" }, last ? t("home.last_order", { date: day(last) }) : t("home.no_orders_yet")),
  ];
}

/** The delivery date, with a badge when it is late, today or tomorrow and the order is not done. */
export function dueLines({ delivery_date: date, status }) {
  const when = dueWhen(date, today());
  const marked = ["pending", "ready"].includes(status) && ["overdue", "today", "tomorrow"].includes(when);
  return [
    marked ? el("span", { class: `badge ${when}` }, icon(when === "overdue" ? "alert" : "clock"), t(`due.${when}`)) : null,
    el("span", {}, date ? day(date) : t("due.none")),
  ];
}

/** One order in a list, which opens the order. title is the customer's name or the order's date.
 *  status, taken: whether to show the status, and the day on which the order was taken. */
export function orderRow(order, title, { status = false, taken = false } = {}) {
  return el("li", {}, el("a", { class: "row order", href: `#/order/${order.id}` },
    el("div", {},
      el("strong", {}, title),
      el("span", {}, order.garments.map(garmentText).join(", ")),
      status ? el("span", { class: "hint" }, t(`status.${order.status}`)) : null,
      taken ? el("span", { class: "hint" }, t("orders.taken", { date: day(order.order_date) })) : null),
    el("div", { class: "due" },
      status && order.delivery_date ? el("span", { class: "hint" }, t("form.delivery_date")) : null, dueLines(order))));
}
