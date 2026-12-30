import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import * as d from "../../static/js/draft.js";
import { newId } from "../../static/js/storage.js";

const LISTS = JSON.parse(readFileSync(new URL("../../app/helpers/garments.json", import.meta.url)));
const label = (key) => `name of ${key}`;
const flag = (code, more = {}) => ({ code, suggested_unit: null, usual: ["28", "60"], ...more });

function shirt(typed = { chest: "40" }) {
  const draft = d.newDraft("2026-12-29", "id-1");
  draft.person.name = "Ramesh";
  const item = d.addItem(draft, "shirt", LISTS, "in");
  for (const size of item.sizes) if (typed[size.key]) d.typeSize(size, typed[size.key]);
  return { draft, item, chest: item.sizes[0] };
}

/** Answers like the server: the given flag for every size that was sent. */
function answer(draft, one, late = []) {
  const { body, use } = d.toCheck(draft);
  return () => use({
    delivery_date: { flags: late },
    items: body.items.map((item) => ({ measurements: item.measurements.map(() => ({ flags: one ? [one] : [] })) })),
  });
}

const saved = {
  id: "o1", customer: { id: "c1", name: "Ramesh", phone: null }, order_date: "2026-05-03", delivery_date: "2026-05-08",
  items: [{
    id: "i1", garment: "shirt", garment_name: "", size_group: "adult", quantity: 2, design_note: "two pockets",
    fabric: { type: "cotton", colour: "blue", length: "2.5", length_unit: "yd", price: null, source: "shop" },
    measurements: [{ key: "chest", label: "", value: "102", unit: "in" }, { key: "old_name", label: "", value: "9", unit: "cm" }],
    photos: [{ id: "p1" }, { id: "p2" }],
  }],
};

test("a new shirt asks for its required sizes, and empty ones are not sent", () => {
  const { draft, item } = shirt({ chest: "40", sleeve: "15 1/2" });
  assert.deepEqual(item.sizes.map((size) => size.key), LISTS.shirt.required);
  assert.deepEqual(d.missingSizes(item, LISTS), ["length", "shoulder", "neck"]);
  assert.deepEqual(d.problems(draft, false), []);
  const body = d.toSave(draft);
  assert.deepEqual(body.items[0].measurements.map(({ key, value, unit, confirmed }) => [key, value, unit, confirmed]),
    [["chest", "40", "in", false], ["sleeve", "15.5", "in", false]]);
  assert.equal(body.items[0].fabric, null);
  assert.equal(body.client_request_id, "id-1");
});

test("a doubtful size needs a tap, and any change needs a new one", () => {
  const { draft, item, chest } = shirt({ chest: "102" });
  answer(draft, flag("unit_mismatch"))();
  assert.ok(d.needsTap(item, chest));
  assert.deepEqual(d.problems(draft, false).map((one) => one.field), ["g1-size-0"]);
  d.confirmSize(item, chest);
  assert.ok(!d.needsTap(item, chest));
  assert.equal(d.toSave(draft).items[0].measurements[0].confirmed, true);
  assert.equal(d.toSave(draft).items[0].measurements[0].value, "102");
  for (const change of [() => { chest.unit = "cm"; }, () => d.typeSize(chest, "103"), () => { item.size_group = "child"; }]) {
    change();
    answer(draft, flag("out_of_range"))();
    assert.ok(d.needsTap(item, chest));
    d.confirmSize(item, chest);
  }
});

test("a late answer about an older number is not shown for the new one", () => {
  const { draft, item, chest } = shirt({ chest: "102" });
  const late = answer(draft, flag("unit_mismatch"));
  d.typeSize(chest, "40");
  late();
  assert.deepEqual(d.reasons(item, chest), []);
});

test("confirming a copied size does not confirm a warning that came later", () => {
  const { draft, item, chest } = shirt({ chest: "102" });
  chest.marks = [{ code: "copied", date: "2026-05-03" }];
  d.confirmSize(item, chest);
  assert.equal(d.toSave(draft).items[0].measurements[0].confirmed, false);
  answer(draft, flag("out_of_range"))();
  assert.ok(d.needsTap(item, chest));
});

test("sizes copied from an old order must each be confirmed or typed again", () => {
  const draft = d.newDraft("2026-12-29", "id-1");
  d.addItem(draft, "pant", LISTS, "in"); // untouched, so it makes room
  d.copySizes(draft, saved, LISTS, "in", label);
  const [item] = draft.items;
  assert.equal(draft.items.length, 1);
  assert.equal(item.id, null);
  assert.equal(item.quantity, "1");
  assert.equal(item.fabric.type + item.design_note, "");
  assert.deepEqual(item.sizes.filter((size) => d.needsTap(item, size)).map((size) => size.typed), ["102", "9"]);
  d.typeSize(item.sizes[0], "41");
  assert.ok(!d.needsTap(item, item.sizes[0]));
});

test("changing the garment keeps every typed size, but asks about each", () => {
  const { item } = shirt({ chest: "40", length: "29" });
  d.changeGarment(item, "pant", LISTS, "in", label);
  assert.deepEqual(item.sizes.filter((size) => size.typed).map((size) => [size.key, size.label, size.typed, d.needsTap(item, size)]),
    [["custom", "name of chest", "40", true], ["length", "", "29", true]]);
  for (const key of LISTS.pant.required) assert.equal(item.sizes.filter((size) => size.key === key).length, 1);
});

test("an edited order keeps its ids and values, and asks only about changes", () => {
  const draft = d.draftFromOrder(saved, LISTS, "in", label);
  answer(draft, flag("out_of_range"), [{ code: "check_date" }])();
  assert.deepEqual(d.problems(draft, false), []);
  const body = d.toSave(draft);
  assert.equal(body.customer_id, "c1");
  assert.ok(!("client_request_id" in body) && !("customer" in body));
  assert.deepEqual(body.delivery_date, { value: "2026-05-08", confirmed: true });
  const [item] = body.items;
  assert.deepEqual([item.id, item.quantity, item.design_note], ["i1", 2, "two pockets"]);
  assert.ok(!Object.keys(item).some((name) => name.startsWith("photo")));
  assert.equal(draft.items[0].photos_saved, 2);
  assert.deepEqual(item.fabric, saved.items[0].fabric);
  assert.deepEqual(item.measurements.map((size) => [size.key, size.label, size.value, size.unit, size.confirmed]),
    [["chest", "", "102", "in", true], ["custom", "name of old_name", "9", "cm", true]]);

  d.typeSize(draft.items[0].sizes[0], "103");
  draft.delivery_date = "2026-05-09";
  answer(draft, flag("out_of_range"), [{ code: "check_date" }])();
  assert.deepEqual(d.problems(draft, false).map((one) => one.field), ["delivery_date", "g1-size-0"]);
});

test("mistakes stop saving", () => {
  const { draft, item, chest } = shirt({ chest: "151/2" });
  assert.equal(d.sizeMistake(chest), "unclear");
  d.addSize(item, "custom", "in");
  const custom = item.sizes.at(-1);
  custom.typed = "9";
  assert.equal(d.sizeMistake(custom), "no_name");
  Object.assign(custom, { typed: "", label: "Dart" });
  assert.equal(d.sizeMistake(custom), "no_number");
  item.quantity = "1.5";
  item.fabric.price = "12,50";
  draft.person.phone = "12ab";
  assert.deepEqual(d.problems(draft, true).map((one) => one.field),
    ["phone", "matches", "g1-quantity", "g1-size-0", "g1-size-5", "g1-price"]);
  item.removed = true;
  assert.deepEqual(d.problems(draft, false).map((one) => one.field), ["phone", "add-garment"]);
});

test("quantities, phones and letters", () => {
  assert.deepEqual(["1", "१२", "100", "101", "0", "2.5", ""].map(d.readQuantity), [1, 12, 100, null, null, null, null]);
  assert.deepEqual(["", "+91 98000-01234", "९८०००१", "123"].map(d.phoneIsFine), [true, true, true, false]);
  assert.deepEqual(["Ramesh", "José", "रमेश", "R. 2"].map(d.hasOtherLetters), [false, false, true, false]);
});

test("ids look like real ones", () => {
  assert.match(newId(), /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.notEqual(newId(), newId());
});

// Spoken orders

const spokenSize = (key, value, codes = [], more = {}) => ({
  key, label: "", value, unit: "in", unit_was_spoken: false, heard: `${key} ${value}`, other_values: [],
  flags: codes.map((code) => flag(code)), ...more,
});
const spoken = (sizes, changes = {}) => ({
  status: "ok", transcript: "words", practice: false, unplaced: [], order_date: "2026-12-29",
  customer: { name: "Ramesh", name_latin: "ramesh", phone: "" },
  delivery_date: { value: null, heard: "", flags: [] },
  items: [{ garment: "shirt", garment_name: "", size_group: "adult", quantity: 1, design_note: "", fabric: null, measurements: sizes }],
  ...changes,
});

test("every doubt from a recording needs its own tap, and typing clears it", () => {
  const codes = ["corrected", "converted_from_feet", "source_not_found", "number_mismatch", "name_unclear"];
  const draft = d.draftFromVoice(spoken(["chest", "length", "sleeve", "neck"].map((key, i) =>
    spokenSize(key, "30", [codes[i]], { other_values: ["29"] }))), LISTS, "in", "id-1");
  const [item] = draft.items;
  assert.equal(d.problems(draft, false).length, 4);
  assert.deepEqual(d.reasons(item, item.sizes[0]), [{ code: "corrected", others: ["29"] }]);
  assert.deepEqual(d.missingSizes(item, LISTS), ["shoulder"]);
  d.confirmSize(item, item.sizes[0]);
  d.typeSize(item.sizes[1], "31");
  assert.deepEqual(d.problems(draft, false).map((one) => one.field), ["g1-size-2", "g1-size-3"]);
  d.confirmSize(item, item.sizes[2]);
  d.confirmSize(item, item.sizes[3]);
  assert.deepEqual(d.problems(draft, false), []);
  const body = d.toSave(draft);
  assert.equal(body.client_request_id, "id-1");
  assert.ok(!JSON.stringify(body).includes("heard"));
});

test("a range doubt is left to the server's check, which also runs again on every change", () => {
  const draft = d.draftFromVoice(spoken([spokenSize("chest", "102", ["unit_mismatch"])]), LISTS, "in", "id-1");
  const [item] = draft.items;
  assert.deepEqual(d.reasons(item, item.sizes[0]), []);
  answer(draft, flag("unit_mismatch", { suggested_unit: "cm" }))();
  assert.ok(d.needsTap(item, item.sizes[0]));
});

test("an unclear spoken delivery date must be chosen or left empty by the tailor", () => {
  const unclear = { delivery_date: { value: null, heard: "after the festival", flags: [{ code: "check_date" }] } };
  const draft = d.draftFromVoice(spoken([], unclear), LISTS, "in", "id-1");
  assert.deepEqual(d.problems(draft, false).map((one) => one.field), ["delivery_date"]);
  draft.delivery_date = "2027-01-01";
  assert.deepEqual(d.problems(draft, false), []);
  draft.delivery_date = "";
  assert.ok(d.deliveryNeedsTap(draft));
  draft.delivery_unclear = false;
  assert.deepEqual(d.problems(draft, false), []);
  assert.equal(d.toSave(draft).delivery_date.value, null);
});

test("changing the garment of a spoken order keeps the words and the doubts", () => {
  const draft = d.draftFromVoice(spoken([spokenSize("length", "30", ["number_mismatch"])]), LISTS, "in", "id-1");
  const [item] = draft.items;
  d.changeGarment(item, "pant", LISTS, "in", label);
  assert.deepEqual(d.reasons(item, item.sizes[0]).map((one) => one.code), ["number_mismatch", "moved"]);
  assert.equal(item.sizes[0].heard, "length 30");
});

test("the tailor hears of chosen photos that a refresh lost", () => {
  const { item } = shirt();
  item.photos_chosen = 3;
  d.countPhotos(item, 3);
  assert.deepEqual([item.photos_chosen, item.photos_lost], [3, 0]);
  d.countPhotos(item, 1);
  d.countPhotos(item, 1); // looking twice does not count them twice
  assert.deepEqual([item.photos_chosen, item.photos_lost], [1, 2]);
});

test("a garment with only a photo is kept when old sizes are copied", () => {
  const { draft, item } = shirt({});
  item.photos_chosen = 1;
  d.addItem(draft, "pant", LISTS, "in"); // nothing in it, so it goes
  d.copySizes(draft, saved, LISTS, "in", label);
  assert.equal(draft.items[0], item);
  assert.equal(draft.items.length, 1 + saved.items.length);
  assert.equal(draft.items[1].photos_saved, 0); // the old photos stay with the old order
});
