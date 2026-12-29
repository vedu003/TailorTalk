import assert from "node:assert/strict";
import test from "node:test";

import { nearestEighth, parseNumber, parsePrice } from "../../static/js/numbers.js";

const READS = {
  "40": "40", " 40 ": "40", "15.5": "15.5", "15,5": "15.5", "15.50": "15.5", ".5": "0.5",
  "15 1/2": "15.5", "15  1/2": "15.5", "15-1/2": "15.5", "15½": "15.5", "15 ½": "15.5", "½": "0.5",
  "1/2": "0.5", "15 1⁄2": "15.5", "15¼": "15.25", "15¾": "15.75",
  "15⅛": "15.13", "15 3/8": "15.38", "15.375": "15.38", "15⅝": "15.63", "15⅞": "15.88",
  "15 3/16": "15.19", "2.005": "2.01", "102": "102", "9999.99": "9999.99", "040": "40",
  "४०": "40", "१५.५": "15.5", "१५ १/२": "15.5", "१५½": "15.5", "٤٠": "40", "٤٠٫٥": "40.5",
  "۴۰": "40", "৪০": "40", "੪੦": "40", "૪૦": "40", "௪௦": "40", "４０": "40",
};
for (const [typed, expected] of Object.entries(READS)) {
  test(`reads "${typed}"`, () => assert.equal(parseNumber(typed), expected));
}

const UNCLEAR = [
  "", " ", "0", "0.0", "-5", "abc", "40 cm", "4 0", "40 41", "1,000", "15,375", "1.2.3", "15.", ".",
  "151/2", "15 2/2", "15 3/2", "15 1/3", "1/0", "15 1/", "15.5½", "1e3", "10000", "9999.999",
  "Infinity", "15.3755", "²", "½½",
];
for (const typed of UNCLEAR) {
  test(`asks again for "${typed}"`, () => assert.equal(parseNumber(typed), null));
}

test("shows the nearest eighth", () => {
  assert.deepEqual(nearestEighth("15.38"), { text: "15⅜", exact: true });
  assert.deepEqual(nearestEighth("15.5"), { text: "15½", exact: true });
  assert.deepEqual(nearestEighth("0.25"), { text: "¼", exact: true });
  assert.deepEqual(nearestEighth("15.3"), { text: "15¼", exact: false });
  assert.deepEqual(nearestEighth("15.97"), { text: "16", exact: false });
  assert.deepEqual(nearestEighth("0.02"), { text: "0", exact: false });
  assert.equal(nearestEighth("15"), null);
});

test("every eighth survives typing and showing", () => {
  for (let i = 1; i < 8; i++) {
    const shown = nearestEighth(parseNumber(`15 ${i}/8`));
    assert.equal(shown.exact, true);
    assert.equal(parseNumber(shown.text), parseNumber(`15 ${i}/8`));
  }
});

test("prices", () => {
  const cases = { "1200": "1200", "1,200": "1200", "1,20,000.50": "120000.50", "०": "0", "0": "0", "१२००": "1200" };
  for (const [typed, price] of Object.entries(cases)) assert.equal(parsePrice(typed), price, typed);
  for (const typed of ["", "12,50", "1.234", "-5", "abc", "123456789", "1,2"]) assert.equal(parsePrice(typed), null, typed);
});
