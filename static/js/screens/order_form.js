// The order form: a new order, changes to a saved one, or a spoken order that came filled in.

import { api } from "../api.js";
import { askFirst, el, heading, icon, loadInto, notice } from "../dom.js";
import {
  addItem, addSize, changeGarment, confirmSize, copySizes, countPhotos, CUSTOM, deliveryFlagged, deliveryNeedsTap, deliveryUnclear,
  draftFromOrder, draftFromVoice, hasContent, hasOtherLetters, isConfirmed, itemsLeft, knownSizes, missingSizes, needsTap, newDraft, OTHER,
  phoneIsFine, problems, readQuantity, reasons, sizeMistake, toCheck, toSave, typeSize,
} from "../draft.js";
import { choiceField, field, selectField, textField } from "../form.js";
import { errorText, languageIn, locale, t } from "../i18n.js";
import { parseNumber, parsePrice, toEnglishDigits } from "../numbers.js";
import { chosenCount, chosenPhotosPart, sendChosen, wrongPhoto } from "../photos.js";
import { customerLines, day, eighths, garmentIcon, garmentText, sizeName, today } from "../records.js";
import { go, session } from "../session.js";
import { dropDraft, findDraft, keepDraft, newId } from "../storage.js";

const FILL_TIME = 90 * 1000; // Gemini gets two tries of 30 seconds
const TYPING_PAUSE = 400; // milliseconds without typing before the server is asked
// After these, nobody can tell whether the order was saved.
const NO_ANSWER = ["offline", "server_error", "service_unavailable"];
// Only these then prove that it was not saved. A lost login, for example, proves nothing.
const NOT_SAVED = ["needs_checking", "invalid_fields", "customer_not_found"];

const labelOf = (key) => sizeName({ key });

export const newOrderScreen = (customerId) => formScreen(customerId ? `new/${customerId}` : "new", async (lists) => {
  const draft = newDraft(today(), newId());
  if (customerId) {
    const { orders, ...customer } = await api("GET", `/customers/${customerId}`);
    draft.customer = { ...customer, last_order_date: orders[0]?.order_date ?? null };
  }
  return { draft, lists };
});

export const editOrderScreen = (orderId) => formScreen(`edit/${orderId}`, async (lists) => ({
  draft: draftFromOrder(await api("GET", `/orders/${orderId}`), lists, session.profile.default_unit, labelOf), lists,
}));

/** A spoken order. The mic screen has put it in storage. */
export const checkScreen = () => formScreen("check", () => {
  go("speak", { replace: true }); // nothing was spoken yet
  return {};
});

function formScreen(route, start) {
  const title = heading(t(route === "check" ? "check.title" : route.startsWith("edit/") ? "form.edit_title" : "form.title"));
  return loadInto(title, async (content) => {
    const lists = await api("GET", "/garments");
    const kept = findDraft(route, session.profile.id);
    const { draft } = kept ? { draft: kept } : await start(lists);
    if (!draft) return;
    orderForm({ route, draft, lists, content, restored: Boolean(kept) });
  });
}

const heardLine = (words) => el("p", { class: "heard" }, t("check.heard", { words }));

function orderForm({ route, draft, lists, content, restored }) {
  const unit = session.profile.default_unit;
  const owner = session.profile.id;
  const editing = Boolean(draft.order_id);
  let tried = false; // Save was tapped, so empty boxes are pointed out from now on
  let matches = [];
  let updates = new Map(); // part of the form -> what to redraw when something changed

  for (const item of draft.items) countPhotos(item, chosenCount(route, item));
  const photoParts = new Map(); // garment -> its photos, kept when the rest of its card is drawn again

  const failure = el("div");
  const customerPart = el("section", { class: "card", "aria-labelledby": "customer-title" });
  const itemsPart = el("div");
  const parts = el("fieldset", { class: "plain-group" },
    customerPart, datesPart(), itemsPart, el("section", { class: "card", "data-field": "add-garment" }));
  const saveButton = el("button", { type: "button", class: "main" });
  const saveNote = el("span", { class: "hint", role: "status" });

  // Redrawing

  const refresh = () => {
    for (const update of [...updates.values()].flat()) update();
    const waiting = problems(draft, asksCustomer()).filter((one) => tried || !one.empty).length;
    const missing = itemsLeft(draft).reduce((sum, item) => sum + missingSizes(item, lists).length, 0);
    saveButton.replaceChildren(icon(waiting ? "alert" : "done"),
      draft.pending ? t("form.save_again") : waiting ? t("form.to_check", { count: waiting }) : t("form.save"));
    saveNote.textContent = missing ? t("form.missing_count", { count: missing }) : "";
  };

  function changed() {
    keepDraft(route, owner, draft);
    refresh();
    checkSoon();
  }

  function errorIn(box, text) {
    box.querySelector(".field-error").textContent = text;
    const input = box.querySelector("input, select, textarea");
    if (text) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  }

  // Asking the server which values look wrong

  let checkTimer = null;
  let newestCheck = 0;
  async function check() {
    clearTimeout(checkTimer);
    const mine = ++newestCheck;
    const { body, use } = toCheck(draft);
    const answer = await api("POST", "/orders/check", body);
    if (mine !== newestCheck) return;
    use(answer);
    refresh();
  }
  function checkSoon() {
    clearTimeout(checkTimer);
    // If this fails, nothing is lost: the values are checked again before saving.
    checkTimer = setTimeout(() => { if (content.isConnected) check().catch(() => {}); }, TYPING_PAUSE);
  }

  // Customer

  const asksCustomer = () => (editing ? !draft.customer
    : !draft.customer && matches.some(({ id }) => !draft.seen.includes(id)));

  let matchTimer = null;
  let newestMatch = 0;
  async function findMatches() {
    clearTimeout(matchTimer);
    if (draft.customer) return;
    const mine = ++newestMatch;
    const { name, phone } = draft.person;
    const digits = toEnglishDigits(phone).replace(/\D/g, "");
    const latin = hasOtherLetters(name) && draft.person.name_latin.trim(); // finds रमेश saved as Ramesh
    const searches = [name.trim().length >= 2 && name.trim(), latin, digits.length >= 6 && digits].filter(Boolean);
    const found = await Promise.all(searches.map((text) => api("GET", `/customers?q=${encodeURIComponent(text)}`)));
    if (mine !== newestMatch) return;
    matches = [...new Map(found.flat().map((one) => [one.id, one])).values()];
    drawMatches();
    refresh();
  }
  const samePhone = (one) => {
    const last = (text) => toEnglishDigits(text ?? "").replace(/\D/g, "").slice(-10);
    return last(draft.person.phone).length >= 6 && last(one.phone) === last(draft.person.phone);
  };

  let drawMatches = () => {};

  function drawCustomer() {
    const title = el("h2", { id: "customer-title" }, t("form.customer"));
    updates.set("customer", []);
    if (draft.customer) {
      const change = el("button", { type: "button", onclick: () => {
        draft.customer = null;
        matches = [];
        drawCustomer();
        changed();
      } }, t("form.change_customer"));
      customerPart.replaceChildren(title, el("div", { class: "chosen" }, el("div", {}, customerLines(draft.customer)), change),
        ...copyPart());
      return;
    }
    const person = draft.person;
    const typed = (name) => (event) => {
      person[name] = event.target.value;
      changed();
      clearTimeout(matchTimer);
      matchTimer = setTimeout(() => { if (content.isConnected) findMatches().catch(() => {}); }, TYPING_PAUSE);
    };
    const name = textField("name", t("form.name"), { value: person.name, maxlength: 100, autocomplete: "off", oninput: typed("name") });
    const phone = textField("phone", t("form.phone"), {
      type: "tel", value: person.phone, maxlength: 30, autocomplete: "off", hint: t("common.optional"), oninput: typed("phone"),
    });
    const latin = textField("name_latin", t("form.name_latin"), {
      value: person.name_latin, maxlength: 100, autocomplete: "off", hint: t("form.name_latin_hint"),
      oninput: (event) => { person.name_latin = event.target.value; changed(); },
    });
    const similar = el("div", { "data-field": "matches", "aria-live": "polite" });

    drawMatches = () => {
      const isNew = !editing && matches.length > 0 && !asksCustomer();
      if (!matches.length) {
        const text = !person.name.trim() ? "" : t(editing ? "home.nobody_found" : "form.will_be_new");
        similar.replaceChildren(el("p", { class: "hint" }, text));
        return;
      }
      const pick = (one) => el("li", { class: "chosen" },
        el("div", {}, customerLines(one), samePhone(one) ? el("span", { class: "badge" }, icon("alert"), t("form.same_phone")) : null),
        el("button", { type: "button", "aria-label": t("form.this_one_name", { name: one.name }), onclick: () => {
          draft.customer = one;
          drawCustomer();
          changed();
        } }, t("form.this_one")));
      similar.replaceChildren(el("div", { class: `ask ${isNew ? "answered" : ""}` },
        el("p", {}, el("strong", {}, t(isNew ? "form.new_chosen" : "form.is_it_one"))),
        el("ul", { class: "list scroll" }, matches.map(pick)),
        editing || isNew ? null : el("button", { type: "button", onclick: () => {
          draft.seen = [...new Set([...draft.seen, ...matches.map(({ id }) => id)])];
          drawMatches();
          changed();
        } }, t("form.new_customer"))));
    };

    updates.set("customer", [() => {
      latin.hidden = editing || !hasOtherLetters(person.name);
      errorIn(name, tried && !person.name.trim() ? t("invalid.customer_name") : "");
      errorIn(phone, phoneIsFine(person.phone) ? "" : t("invalid.phone"));
    }]);
    customerPart.replaceChildren(title, el("div", { class: "columns" }, name, phone, latin), similar);
    drawMatches();
  }

  function copyPart() {
    const last = draft.customer.last_order_date;
    if (editing || draft.copied || draft.voice || !last) return [];
    const problem = el("div");
    const button = el("button", { type: "button", onclick: async () => {
      button.disabled = true;
      try {
        const { orders } = await api("GET", `/customers/${draft.customer.id}`);
        if (orders.length) copySizes(draft, await api("GET", `/orders/${orders[0].id}`), lists, unit, labelOf);
        draft.copied = true;
        drawCustomer();
        drawItems();
        changed();
      } catch (error) {
        problem.replaceChildren(notice(errorText(error)));
        button.disabled = false;
      }
    } }, t("form.copy_sizes", { date: day(last) }));
    return [el("div", { class: "below" }, problem, button)];
  }

  // Dates

  function datesPart() {
    const order = textField("order_date", t("form.order_date"), {
      type: "date", value: draft.order_date, oninput: (event) => { draft.order_date = event.target.value; changed(); },
    });
    const delivery = textField("delivery_date", t("form.delivery_date"), {
      type: "date", value: draft.delivery_date, oninput: (event) => { draft.delivery_date = event.target.value; changed(); },
    });
    const doubt = el("div", { "aria-live": "polite" });
    if (draft.delivery_heard) delivery.append(heardLine(draft.delivery_heard));
    delivery.append(doubt);
    let shown = null;
    const update = () => {
      order.querySelector(".hint").textContent = draft.order_date ? day(draft.order_date) : "";
      errorIn(order, tried && !draft.order_date ? t("invalid.empty") : "");
      delivery.querySelector(".hint").textContent = draft.delivery_date ? day(draft.delivery_date) : t("common.optional");
      const state = deliveryUnclear(draft) ? "unclear" : !deliveryFlagged(draft) ? "" : deliveryNeedsTap(draft) ? "ask" : "ok";
      if (state + draft.delivery_date === shown) return;
      shown = state + draft.delivery_date;
      if (state === "unclear") {
        doubt.replaceChildren(doubtBox([t("flag.unclear_date")], [], () => {
          draft.delivery_unclear = false;
          changed();
          delivery.querySelector("input").focus();
        }, t("check.no_date")));
        return;
      }
      doubt.replaceChildren(...(state === "ask" ? [doubtBox([t("flag.check_date")], [], () => {
        draft.delivery_ok = draft.delivery_date;
        changed();
        doubt.querySelector(".confirmed").focus();
      })] : state === "ok" ? [confirmedText()] : []));
    };
    updates.set("dates", [update]);
    return el("section", { class: "card" }, el("div", { class: "columns" }, order, delivery));
  }

  const confirmedText = () => el("p", { class: "confirmed", tabindex: "-1" }, icon("done"), t("form.confirmed"));

  const doubtBox = (texts, buttons, confirm, confirmText = t("form.correct")) => el("div", { class: "ask" },
    texts.map((text) => el("p", {}, icon("alert"), el("span", {}, text))),
    el("div", { class: "buttons" }, buttons, el("button", { type: "button", onclick: confirm }, icon("done"), confirmText)));

  // Garments

  function drawItems() {
    for (const name of updates.keys()) if (/^g\d+$/.test(name)) updates.delete(name);
    itemsPart.replaceChildren(...draft.items.map(itemCard));
  }

  function redraw(item) {
    const card = itemCard(item);
    itemsPart.querySelector(`#card-${item.uid}`).replaceWith(card);
    changed();
    return card;
  }

  const garmentChoices = () => [...Object.keys(lists), OTHER]
    .map((garment) => [garment, garment === OTHER ? t("form.other_garment") : garmentText({ garment })]);

  function drawAddGarment() {
    const box = parts.querySelector("[data-field=add-garment]");
    const error = el("p", { class: "field-error" });
    updates.set("add", [() => {
      error.textContent = tried && !itemsLeft(draft).length ? t("invalid.garment") : "";
    }]);
    box.replaceChildren(el("h2", {}, t("form.add_garment")),
      el("div", { class: "buttons" }, garmentChoices().map(([garment, text]) => el("button", {
        type: "button",
        onclick: () => {
          const item = addItem(draft, garment, lists, unit);
          itemsPart.append(itemCard(item));
          changed();
          itemsPart.lastElementChild.querySelector("h2").focus();
        },
      }, icon("add"), text))), error);
  }

  function itemCard(item) {
    const mine = [];
    updates.set(item.uid, mine);
    const id = `card-${item.uid}`;
    const nameOf = () => (item.garment === OTHER ? item.garment_name.trim() || t("form.other_garment") : garmentText(item));

    if (item.removed) {
      return el("section", { class: "card removed", id }, el("p", { role: "status" }, t("form.removed", { garment: nameOf() })),
        el("button", { type: "button", onclick: () => {
          item.removed = false;
          redraw(item).querySelector("h2").focus();
        } }, t("form.undo")));
    }

    const title = el("h2", { tabindex: "-1" });
    const remove = el("button", { type: "button", onclick: () => {
      item.removed = true;
      redraw(item).querySelector("button").focus();
    } }, icon("remove"), t("form.remove"));

    const kind = selectField(`${item.uid}-garment`, t("form.garment"), garmentChoices(), item.garment);
    kind.addEventListener("change", (event) => {
      changeGarment(item, event.target.value, lists, unit, labelOf);
      redraw(item).querySelector("select").focus();
    });

    const name = textField(`${item.uid}-name`, t("form.garment_name"), {
      value: item.garment_name, maxlength: 100, hint: t("form.garment_name_hint"),
      oninput: (event) => { item.garment_name = event.target.value; changed(); },
    });
    name.hidden = item.garment !== OTHER;

    const group = choiceField(`${item.uid}-group`, t("form.size_group"),
      [["adult", t("form.adult")], ["child", t("form.child")]], item.size_group);
    group.addEventListener("change", (event) => { item.size_group = event.target.value; changed(); });

    mine.push(() => {
      title.textContent = nameOf();
      errorIn(name, tried && !item.garment_name.trim() ? t("invalid.empty") : "");
    });

    return el("section", { class: "card item", id }, el("div", { class: "card-top" }, garmentIcon(item), title, remove),
      el("div", { class: "columns" }, kind, name, group, quantityField(item, mine)),
      el("h3", {}, t("form.sizes")),
      el("div", { class: "sizes" }, item.sizes.map((size, index) => sizeField(item, size, index, mine))),
      moreSizes(item),
      fabricPart(item, mine),
      notePart(item),
      photosOf(item));
  }

  function photosOf(item) {
    if (!photoParts.has(item.uid)) {
      photoParts.set(item.uid, chosenPhotosPart({ route, item, changed: () => { if (content.isConnected) changed(); } }));
    }
    return photoParts.get(item.uid);
  }

  function quantityField(item, mine) {
    const box = textField(`${item.uid}-quantity`, t("form.quantity"), {
      value: item.quantity, inputmode: "numeric", maxlength: 3, autocomplete: "off",
      oninput: (event) => { item.quantity = event.target.value; changed(); },
    });
    const input = box.querySelector("input");
    const step = (by, text, label) => el("button", { type: "button", "aria-label": label, onclick: () => {
      const next = (readQuantity(item.quantity) ?? 1) + by;
      if (next < 1 || next > 100) return;
      input.value = item.quantity = String(next);
      changed();
    } }, text);
    const row = el("div", { class: "with-button" });
    input.replaceWith(row);
    row.append(step(-1, "−", t("form.less")), input, step(1, "+", t("form.more")));
    mine.push(() => errorIn(box, readQuantity(item.quantity) === null ? t("invalid.quantity") : ""));
    return box;
  }

  function sizeField(item, size, index, mine) {
    const custom = size.key === CUSTOM;
    const fixed = lists[item.garment]?.required.includes(size.key);
    const input = el("input", {
      type: "text", inputmode: "decimal", autocomplete: "off", maxlength: 20, value: size.typed,
      oninput: (event) => { typeSize(size, event.target.value); changed(); },
    });
    const box = field(`${item.uid}-size-${index}`, custom ? t("form.number") : sizeName(size), input);
    box.classList.add("size");
    // Changes only the unit, never the number.
    const unitButton = el("button", { type: "button", class: "unit", onclick: () => {
      size.unit = size.unit === "in" ? "cm" : "in";
      size.usual_unit = false;
      changed();
    } });
    const row = el("div", { class: "with-button" });
    input.replaceWith(row);
    row.append(input, unitButton);
    if (!fixed) {
      row.append(el("button", { type: "button", "aria-label": t("form.remove_size", { size: sizeName(size) }), onclick: () => {
        item.sizes.splice(index, 1);
        redraw(item).querySelector("[data-more]").focus();
      } }, icon("remove")));
    }
    if (custom) {
      box.prepend(textField(`${item.uid}-label-${index}`, t("form.size_name"), {
        value: size.label, maxlength: 100, autocomplete: "off",
        oninput: (event) => { size.label = event.target.value; changed(); },
      }));
    }
    const note = el("div", { "aria-live": "polite" });
    const usualUnit = el("p", { class: "hint" }, t("check.usual_unit"));
    if (size.heard) box.append(heardLine(size.heard));
    box.append(usualUnit, note);
    const own = { hint: box.querySelector(`#hint-${item.uid}-size-${index}`), error: box.querySelector(`#error-${item.uid}-size-${index}`) };

    let shown = null;
    mine.push(() => {
      unitButton.textContent = t(`unit.short_${size.unit}`);
      unitButton.setAttribute("aria-label", t("form.unit_is", { unit: t(`unit.${size.unit}`) }));
      const value = parseNumber(size.typed);
      usualUnit.hidden = !size.usual_unit || value === null;
      const mistake = sizeMistake(size);
      const started = tried || item.sizes.some((one) => one.typed.trim());
      const absent = fixed && !size.typed.trim() && started;
      own.error.textContent = mistake ? t(`invalid.size_${mistake}`) : absent ? t("form.is_missing", { size: sizeName(size) }) : "";
      if (mistake) input.setAttribute("aria-invalid", "true");
      else input.removeAttribute("aria-invalid");
      const fraction = value ? eighths(value, size.unit) : "";
      own.hint.textContent = value && (value !== size.typed.trim() || fraction) ? `= ${value}${fraction}` : "";

      const why = reasons(item, size);
      const state = needsTap(item, size) ? "ask" : isConfirmed(item, size) ? "ok" : "";
      const now = [state, value, size.unit, ...why.map((one) => one.code)].join("|");
      if (now === shown) return; // so that a button is not swapped away under the tailor's finger
      shown = now;
      const suggested = why.find((one) => one.suggested_unit)?.suggested_unit;
      note.replaceChildren(...(state === "ask" ? [doubtBox(
        why.map((one) => reasonText(one, size)),
        suggested ? [el("button", { type: "button", onclick: () => {
          size.unit = suggested;
          size.usual_unit = false;
          changed();
          input.focus();
        } }, t("form.did_you_mean", { size: `${value} ${t(`unit.short_${suggested}`)}` }))] : [],
        () => {
          confirmSize(item, size);
          changed();
          note.querySelector(".confirmed").focus();
        },
      )] : state === "ok" ? [confirmedText()] : []));
    });
    return box;
  }

  function reasonText({ code, usual, date, others }, size) {
    if (code === "copied") return t("flag.copied", { date: day(date) });
    if (code === "corrected") return t("flag.corrected", { others: others.join(", ") });
    if (!usual) return t(`flag.${code}`);
    const [low, high] = usual;
    return t("flag.out_of_range", { low, high, unit: t(`unit.short_${size.unit}`) });
  }

  function moreSizes(item) {
    const used = item.sizes.map((size) => size.key);
    const options = [["", t("form.choose_size")],
      ...knownSizes(item.garment, lists).filter((key) => !used.includes(key)).map((key) => [key, sizeName({ key })]),
      [CUSTOM, t("form.other_size")]];
    const box = selectField(`${item.uid}-more`, t("form.add_size"), options, "");
    const select = box.querySelector("select");
    select.dataset.more = "";
    select.addEventListener("change", () => {
      if (!select.value) return;
      addSize(item, select.value, unit);
      const added = redraw(item).querySelector(".sizes").lastElementChild;
      added.querySelector("input").focus();
    });
    return box;
  }

  function fabricPart(item, mine) {
    const fabric = item.fabric;
    const text = (key, label, attributes) => textField(`${item.uid}-${key}`, label, {
      value: fabric[key], maxlength: 100, autocomplete: "off",
      oninput: (event) => { fabric[key] = event.target.value; changed(); }, ...attributes,
    });
    const length = text("length", t("fabric.length"), { inputmode: "decimal", maxlength: 20 });
    const price = text("price", t("fabric.price"), { inputmode: "decimal", maxlength: 20 });
    const lengthInput = length.querySelector("input");
    const lengthUnit = el("select", { "aria-label": t("fabric.length_unit"), value: fabric.length_unit,
      onchange: (event) => { fabric.length_unit = event.target.value; changed(); } },
    ["m", "yd"].map((one) => el("option", { value: one }, t(`unit.${one}`))));
    const row = el("div", { class: "with-button" });
    lengthInput.replaceWith(row);
    row.append(lengthInput, lengthUnit);
    const source = selectField(`${item.uid}-source`, t("fabric.source"),
      [["", t("fabric.source_unknown")], ["shop", t("fabric.source_shop")], ["customer", t("fabric.source_customer")]], fabric.source);
    source.addEventListener("change", (event) => { fabric.source = event.target.value; changed(); });

    mine.push(() => {
      const unclear = (typed, read) => (typed.trim() && read(typed) === null ? t("invalid.size_unclear") : "");
      errorIn(length, unclear(fabric.length, parseNumber));
      errorIn(price, unclear(fabric.price, parsePrice));
    });
    const filled = Object.entries(fabric).some(([key, value]) => key !== "length_unit" && value);
    return el("details", { open: filled }, el("summary", {}, t("fabric.title")),
      item.fabric_heard ? heardLine(item.fabric_heard) : null, el("div", { class: "columns" },
      text("type", t("fabric.type")), text("colour", t("fabric.colour")), length, price, source));
  }

  function notePart(item) {
    const area = el("textarea", { rows: 3, maxlength: 2000, value: item.design_note,
      oninput: (event) => { item.design_note = event.target.value; changed(); } });
    return el("details", { open: Boolean(item.design_note) }, el("summary", {}, t("form.note")),
      field(`${item.uid}-note`, t("form.note_label"), area));
  }

  // Saving

  function jumpTo({ field: name }) {
    const place = content.querySelector(`[data-field="${name}"]`);
    if (place.closest("details")) place.closest("details").open = true;
    place.scrollIntoView({ block: "center" });
    (place.querySelector(".ask button") ?? place.querySelector("[aria-invalid]") ?? place.querySelector("input, button"))
      .focus({ preventScroll: true });
  }

  const stops = () => problems(draft, asksCustomer());

  async function send() {
    if (editing) return api("PUT", `/orders/${draft.order_id}`, toSave(draft));
    // If no answer comes, the same order is sent again, unchanged. The server then saves it only
    // once. The form stays closed until then: a change made now could silently be lost.
    draft.pending ??= toSave(draft);
    keepDraft(route, owner, draft);
    try {
      return await api("POST", "/orders", draft.pending);
    } catch (error) {
      if (NO_ANSWER.includes(error.code)) draft.unsure = true;
      else if (!draft.unsure || NOT_SAVED.includes(error.code)) {
        draft.pending = null;
        draft.unsure = false;
      }
      keepDraft(route, owner, draft);
      throw error;
    }
  }

  async function save() {
    if (saveButton.disabled) return;
    saveButton.disabled = parts.disabled = true;
    failure.replaceChildren();
    let next = null;
    try {
      if (!draft.pending) {
        tried = true;
        const [wrong] = await Promise.all([wrongPhoto(route, itemsLeft(draft)), check(), findMatches()]);
        [next] = wrong ? [{ field: `photos-${wrong.uid}` }] : stops();
      }
      if (!next) {
        saveButton.textContent = t("common.wait");
        const { id } = await send();
        sendChosen(route, id, itemsLeft(draft)); // the order is safe now, whatever happens to a photo
        dropDraft(route);
        if (!content.isConnected) return; // the tailor has gone to another screen
        session.message = ["order.saved", "good"];
        go(`order/${id}`, { replace: true });
        return;
      }
    } catch (error) {
      if (error.code === "needs_checking") await check().catch(() => {});
      failure.replaceChildren(notice(draft.pending ? t("form.maybe_saved") : errorText(error)));
    }
    saveButton.disabled = false;
    parts.disabled = Boolean(draft.pending);
    refresh();
    if (next) jumpTo(next);
  }

  saveButton.addEventListener("click", save);
  const startAgain = el("button", { type: "button", onclick: async () => {
    if (!await askFirst(t("form.start_again_ask"), t("form.start_again"))) return;
    dropDraft(route);
    go(route); // for a spoken order, this leads back to the mic
  } }, t("form.start_again"));

  /** Fills the form from the same words again, without speaking. */
  async function fillAgain(button) {
    if (hasContent(draft) && !await askFirst(t("check.fill_again_ask"), t("check.fill_again"))) return;
    failure.replaceChildren();
    button.disabled = saveButton.disabled = parts.disabled = true;
    button.lastChild.textContent = t("common.wait");
    let problem;
    try {
      const { transcript, language } = draft.voice;
      const answer = await api("POST", "/voice/extract", { transcript }, { timeout: FILL_TIME });
      problem = answer.error_code && t(`error.${answer.error_code}`);
      if (answer.status === "ok") {
        dropDraft(route); // with the photos chosen for the old garments
        keepDraft(route, owner, draftFromVoice({ ...answer, detected_language: language }, lists, unit, newId()));
        if (content.isConnected) go(route);
        return;
      }
    } catch (error) {
      problem = errorText(error);
    }
    button.disabled = saveButton.disabled = parts.disabled = false;
    button.lastChild.textContent = t("check.fill_again");
    failure.replaceChildren(notice(problem ?? t("check.not_filled")));
  }

  /** What was heard, and what still has no place. Stays on top while the tailor checks. */
  function voicePart() {
    const { transcript, filled, unplaced, practice, language, error } = draft.voice;
    const empty = filled && !hasContent(draft) && !unplaced.length; // only a chat, for example
    const again = el("button", { type: "button", class: "main", onclick: () => fillAgain(again) }, icon("done"), t("check.fill_again"));
    const found = language && !practice && session.profile.speech_language === "auto";
    return el("section", { class: "card" },
      practice ? notice(t("check.practice")) : null,
      el("p", {}, el("strong", {}, t(empty ? "check.nothing" : filled ? "check.explain" : "check.not_filled"))),
      error && !draft.pending ? el("div", {}, el("p", {}, t(`error.${error}`)), again) : null,
      unplaced.length ? el("div", { class: "ask" },
        el("p", {}, icon("alert"), el("strong", {}, t("check.unplaced"))),
        el("ul", {}, unplaced.map((words) => el("li", {}, words)))) : null,
      el("details", { open: !filled || empty }, el("summary", {}, t("check.everything")), el("blockquote", { dir: "auto" }, transcript),
        found ? el("p", { class: "hint" }, t("check.language", { language: languageIn(locale(), language) })) : null),
      draft.pending ? null : startAgain);
  }

  drawCustomer();
  drawAddGarment();
  drawItems();
  parts.disabled = Boolean(draft.pending);
  if (draft.pending) failure.append(notice(t("form.maybe_saved")));
  content.replaceChildren(
    ...(draft.voice ? [voicePart()] : restored && !draft.pending ? [el("div", { class: "card chosen" }, el("p", {}, t("form.restored")), startAgain)] : []),
    parts,
    el("div", { class: "save-bar" }, failure, saveNote, saveButton));
  refresh();
  checkSoon();
  findMatches().catch(() => {});
}
