// The order form's contents while the tailor is filling it in. No page and no network here, so
// that these rules can be tested by themselves (tests/js/draft.test.mjs).
//
// The typed text is kept exactly as typed. A doubtful value needs the tailor's tap, and that tap is
// remembered together with the exact value, unit and reason. Any later change makes it count no more.

import { parseNumber, parsePrice, toEnglishDigits } from "./numbers.js";

export const OTHER = "other"; // a garment that is not in the list
export const CUSTOM = "custom"; // a size that is not in the list

export function newDraft(today, requestId) {
  return {
    request_id: requestId, // stays the same until the order is saved, so a double tap saves once
    order_id: null, // the saved order that is being edited
    customer: null, // a saved customer that the tailor chose
    person: { name: "", name_latin: "", phone: "" }, // a new customer
    seen: [], // similar customers that the tailor said are other people
    order_date: today,
    delivery_date: "", delivery_ok: "", delivery_saved: "", delivery_flag: null,
    delivery_heard: "", delivery_unclear: false, // spoken, but no clear date
    items: [],
    next: 1,
    copied: false,
    voice: null, // for a spoken order: { transcript, filled, unplaced, practice, language, error }
    pending: null, // what was sent, until the server has answered
    unsure: false, // no answer came, so the order may already be saved
  };
}

const newSize = (key, unit, label = "") =>
  ({ key, label, typed: "", unit, ok: "", saved: "", flag: null, marks: [], heard: "", usual_unit: false });

/** Which size names a garment may have. A garment outside the list may use any of them. */
export function knownSizes(garment, lists) {
  if (garment !== OTHER) return Object.keys(lists[garment].measurements);
  return [...new Set(Object.values(lists).flatMap((list) => Object.keys(list.measurements)))];
}

const required = (garment, lists) => lists[garment]?.required ?? [];

export function addSize(item, key, unit) {
  item.sizes.push(newSize(key, unit));
}

function addMissing(item, lists, unit) {
  const present = item.sizes.map((size) => size.key);
  for (const key of required(item.garment, lists)) if (!present.includes(key)) addSize(item, key, unit);
}

export function addItem(draft, garment, lists, unit) {
  const item = {
    uid: `g${draft.next++}`, id: null, removed: false,
    garment, garment_name: "", size_group: "adult", quantity: "1",
    fabric: { type: "", colour: "", length: "", length_unit: "m", price: "", source: "" },
    sizes: [], design_note: "",
    // The photos themselves are in the page's memory (photos.js). A refresh loses those not sent yet.
    photos_saved: 0, photos_chosen: 0, photos_lost: 0,
  };
  addMissing(item, lists, unit);
  draft.items.push(item);
  return item;
}

/** Adds a garment of a saved order. A name that has since left the lists is kept as a custom one. */
function addSaved(draft, saved, lists, unit, labelOf) {
  const known = saved.garment === OTHER || saved.garment in lists;
  const item = addItem(draft, known ? saved.garment : OTHER, lists, unit);
  item.garment_name = saved.garment_name || (known ? "" : saved.garment);
  item.size_group = saved.size_group;
  const names = knownSizes(item.garment, lists);
  item.sizes = saved.measurements.map(({ key, label, value, unit: sizeUnit }) => {
    const size = key === CUSTOM || names.includes(key)
      ? newSize(key, sizeUnit, label) : newSize(CUSTOM, sizeUnit, label || labelOf(key));
    return { ...size, typed: value };
  });
  addMissing(item, lists, unit);
  return item;
}

export function draftFromOrder(order, lists, unit, labelOf) {
  const draft = newDraft(order.order_date, null);
  draft.order_id = order.id;
  draft.customer = order.customer;
  draft.delivery_date = draft.delivery_saved = order.delivery_date ?? "";
  for (const saved of order.items) {
    const item = addSaved(draft, saved, lists, unit, labelOf);
    item.id = saved.id;
    item.quantity = String(saved.quantity);
    item.design_note = saved.design_note;
    item.photos_saved = saved.photos.length;
    for (const [name, value] of Object.entries(saved.fabric ?? {})) item.fabric[name] = value ?? "";
    // These exact values were checked when they were saved, so they are not asked about again.
    for (const size of item.sizes) if (size.typed) size.saved = signature(item, size);
  }
  return draft;
}

// These flags depend on the recording, so only this page can enforce them. The others are found again
// by the server whenever a value changes.
const FROM_RECORDING = ["converted_from_feet", "corrected", "source_not_found", "number_mismatch", "name_unclear"];

/** Whether the tailor has put anything in, which a newly filled form would replace. */
export const hasContent = (draft) => Boolean(draft.customer || draft.items.length || draft.delivery_date
  || Object.values(draft.person).some((text) => text.trim()));

/** Compares a kept draft with the chosen photos that are still in memory, so that the tailor hears of lost ones. */
export function countPhotos(item, inMemory) {
  item.photos_lost += Math.max(0, item.photos_chosen - inMemory);
  item.photos_chosen = inMemory;
}

/** The server's answer to a recording. No value is changed here, and none counts as checked. */
export function draftFromVoice(answer, lists, unit, requestId) {
  const draft = newDraft(answer.order_date, requestId);
  Object.assign(draft.person, answer.customer);
  draft.delivery_date = answer.delivery_date.value ?? "";
  draft.delivery_heard = answer.delivery_date.heard;
  draft.delivery_unclear = !draft.delivery_date && answer.delivery_date.flags.length > 0;
  draft.voice = {
    transcript: answer.transcript, filled: answer.status === "ok", unplaced: answer.unplaced, practice: answer.practice,
    language: answer.detected_language, error: answer.error_code,
  };
  for (const spoken of answer.items) {
    const item = addItem(draft, spoken.garment, lists, unit);
    item.garment_name = spoken.garment_name;
    item.size_group = spoken.size_group;
    item.quantity = String(spoken.quantity);
    item.design_note = spoken.design_note;
    const { heard = "", ...fabric } = spoken.fabric ?? {};
    for (const [name, value] of Object.entries(fabric)) item.fabric[name] = value ?? "";
    item.fabric_heard = heard;
    item.sizes = spoken.measurements.map((size) => ({
      ...newSize(size.key, size.unit, size.label),
      typed: size.value, heard: size.heard, usual_unit: !size.unit_was_spoken,
      marks: size.flags.filter(({ code }) => FROM_RECORDING.includes(code))
        .map(({ code }) => (code === "corrected" ? { code, others: size.other_values } : { code })),
    }));
    addMissing(item, lists, unit);
  }
  return draft;
}

const touched = (item) =>
  item.id || item.garment_name || item.design_note || item.photos_chosen || item.photos_lost || item.sizes.some((size) => size.typed)
  || Object.entries(item.fabric).some(([name, value]) => name !== "length_unit" && value);

/** Copies garments and sizes only, not the fabric or notes. Every copied size must be confirmed. */
export function copySizes(draft, order, lists, unit, labelOf) {
  draft.items = draft.items.filter(touched);
  for (const saved of order.items) {
    const item = addSaved(draft, saved, lists, unit, labelOf);
    for (const size of item.sizes) if (size.typed) size.marks = [{ code: "copied", date: order.order_date }];
  }
  draft.copied = true;
}

/** Nothing typed is lost. But a shirt's length is not a pant's, so every kept size must be confirmed. */
export function changeGarment(item, garment, lists, unit, labelOf) {
  if (garment === item.garment) return;
  const names = knownSizes(garment, lists);
  item.garment = garment;
  item.garment_name = "";
  item.sizes = item.sizes.filter((size) => size.typed.trim()).map((size) => {
    const keeps = size.key === CUSTOM || names.includes(size.key);
    return {
      ...newSize(keeps ? size.key : CUSTOM, size.unit, keeps ? size.label : labelOf(size.key)),
      typed: size.typed, heard: size.heard, usual_unit: size.usual_unit,
      marks: [...size.marks.filter((mark) => mark.code !== "moved"), { code: "moved" }],
    };
  });
  addMissing(item, lists, unit);
}

// Doubtful values

const signature = (item, size) =>
  [item.garment, item.size_group, size.key, parseNumber(size.typed), size.unit].join("|");

const currentFlag = (item, size) => {
  const now = signature(item, size);
  return size.flag?.for === now && size.saved !== now ? size.flag : null;
};

/** Why this size needs a tap: a flag about the value, or marks about where it came from. */
export function reasons(item, size) {
  if (parseNumber(size.typed) === null) return [];
  return [currentFlag(item, size), ...size.marks].filter(Boolean);
}

const stamp = (item, size) =>
  [signature(item, size), ...reasons(item, size).map((reason) => reason.code)].join("|");

export const isConfirmed = (item, size) => reasons(item, size).length > 0 && size.ok === stamp(item, size);
export const needsTap = (item, size) => reasons(item, size).length > 0 && !isConfirmed(item, size);
export const confirmSize = (item, size) => { size.ok = stamp(item, size); };

export function typeSize(size, text) {
  size.typed = text;
  size.marks = []; // the tailor has just typed it for this garment
}

export const deliveryFlagged = (draft) =>
  Boolean(draft.delivery_date) && draft.delivery_flag?.for === draft.delivery_date
  && draft.delivery_saved !== draft.delivery_date;
export const deliveryUnclear = (draft) => draft.delivery_unclear && !draft.delivery_date;
export const deliveryNeedsTap = (draft) =>
  deliveryUnclear(draft) || (deliveryFlagged(draft) && draft.delivery_ok !== draft.delivery_date);

// Mistakes that must be put right before saving

export const phoneIsFine = (text) =>
  !text.trim() || /^\+?[0-9]{6,15}$/.test(toEnglishDigits(text).replace(/[\s().\-\u2010-\u2015]/g, ""));
export const hasOtherLetters = (name) => /[^\p{Script=Latin}\P{L}]/u.test(name);

export function readQuantity(text) {
  const number = parseNumber(text);
  return number !== null && /^\d+$/.test(number) && Number(number) <= 100 ? Number(number) : null;
}

/** "unclear", "no_number", "no_name" or null */
export function sizeMistake(size) {
  const typed = size.typed.trim();
  if (typed && parseNumber(typed) === null) return "unclear";
  if (size.key !== CUSTOM) return null;
  if (size.label.trim() && !typed) return "no_number";
  return typed && !size.label.trim() ? "no_name" : null;
}

export const missingSizes = (item, lists) => item.sizes
  .filter((size) => !size.typed.trim() && required(item.garment, lists).includes(size.key))
  .map((size) => size.key);

export const itemsLeft = (draft) => draft.items.filter((item) => !item.removed);

/** Everything that stops saving, from top to bottom. field is the data-field of its place in the form.
 *  empty means that it was never filled in, which is not pointed out before the tailor taps Save. */
export function problems(draft, askCustomer) {
  const found = [];
  const add = (wrong, field, empty = false) => { if (wrong) found.push({ field, empty }); };
  if (!draft.customer) {
    add(!draft.person.name.trim(), "name", true);
    add(!phoneIsFine(draft.person.phone), "phone");
    add(askCustomer, "matches");
  }
  add(!draft.order_date, "order_date", true);
  add(deliveryNeedsTap(draft), "delivery_date");
  const items = itemsLeft(draft);
  for (const item of items) {
    add(item.garment === OTHER && !item.garment_name.trim(), `${item.uid}-name`, true);
    add(readQuantity(item.quantity) === null, `${item.uid}-quantity`);
    item.sizes.forEach((size, i) => add(sizeMistake(size) || needsTap(item, size), `${item.uid}-size-${i}`));
    add(item.fabric.length.trim() && parseNumber(item.fabric.length) === null, `${item.uid}-length`);
    add(item.fabric.price.trim() && parsePrice(item.fabric.price) === null, `${item.uid}-price`);
  }
  add(!items.length, "add-garment", true);
  return found;
}

// What is sent to the server

/** The part that the server can check now, and what to do with its answer. */
export function toCheck(draft) {
  const sent = itemsLeft(draft).map((item) => ({
    item,
    sizes: item.sizes.filter((size) => size.key !== CUSTOM && parseNumber(size.typed) !== null)
      .map((size) => ({ size, for: signature(item, size) })),
  }));
  const delivery = draft.delivery_date;
  return {
    body: {
      delivery_date: { value: delivery || null },
      items: sent.map(({ item, sizes }) => ({
        garment: item.garment, garment_name: item.garment_name.trim() || "-", size_group: item.size_group,
        measurements: sizes.map(({ size }) => ({ key: size.key, value: parseNumber(size.typed), unit: size.unit })),
      })),
    },
    // Each flag keeps the value it is about. If the tailor typed on meanwhile, it does not show.
    use(answer) {
      const [late] = answer.delivery_date.flags;
      draft.delivery_flag = late ? { ...late, for: delivery } : null;
      sent.forEach(({ sizes }, i) => sizes.forEach((one, m) => {
        const [flag] = answer.items[i].measurements[m].flags;
        one.size.flag = flag ? { ...flag, for: one.for } : null;
      }));
    },
  };
}

function fabricToSave(fabric) {
  const { type, colour, length, length_unit, price, source } = fabric;
  const filled = {
    type: type.trim(), colour: colour.trim(), length: parseNumber(length), price: parsePrice(price),
    source: source || null,
  };
  return Object.values(filled).some((value) => value) || filled.price !== null
    ? { ...filled, length_unit } : null;
}

/** Call this only when problems() is empty. */
export function toSave(draft) {
  const body = {
    order_date: draft.order_date,
    delivery_date: {
      value: draft.delivery_date || null,
      confirmed: Boolean(draft.delivery_date) && [draft.delivery_ok, draft.delivery_saved].includes(draft.delivery_date),
    },
    items: itemsLeft(draft).map((item) => ({
      ...(item.id && { id: item.id }),
      garment: item.garment, garment_name: item.garment_name.trim(), size_group: item.size_group,
      quantity: readQuantity(item.quantity), design_note: item.design_note.trim(),
      fabric: fabricToSave(item.fabric),
      measurements: item.sizes.filter((size) => size.typed.trim()).map((size) => ({
        key: size.key, label: size.label.trim(), value: parseNumber(size.typed), unit: size.unit,
        confirmed: size.saved === signature(item, size)
          || (currentFlag(item, size) !== null && isConfirmed(item, size)),
      })),
    })),
  };
  if (draft.customer) body.customer_id = draft.customer.id;
  else {
    const { name, name_latin, phone } = draft.person;
    body.customer = { name: name.trim(), name_latin: hasOtherLetters(name) ? name_latin.trim() : "", phone: phone.trim() };
  }
  if (!draft.order_id) body.client_request_id = draft.request_id;
  return body;
}
