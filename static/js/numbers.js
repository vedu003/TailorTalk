// Reads the numbers that tailors type, and shows sizes in eighths of an inch.
// Works in whole hundredths, never in floating point, so that no size changes by accident.

const FRACTIONS = {
  "½": "1/2", "¼": "1/4", "¾": "3/4", "⅛": "1/8", "⅜": "3/8", "⅝": "5/8", "⅞": "7/8",
};
const EIGHTHS = ["", "⅛", "¼", "⅜", "½", "⅝", "¾", "⅞"];

// The zero of each script. Its other nine digits follow it.
const ZEROS = [
  0x0660, // Arabic
  0x06f0, // Urdu, Persian
  0x0966, // Hindi, Marathi, Nepali
  0x09e6, // Bengali
  0x0a66, // Punjabi
  0x0ae6, // Gujarati
  0x0b66, // Odia
  0x0be6, // Tamil
  0x0c66, // Telugu
  0x0ce6, // Kannada
  0x0d66, // Malayalam
  0x0de6, // Sinhala
  0x0e50, // Thai
  0x0ed0, // Lao
  0x1040, // Burmese
  0x17e0, // Khmer
  0xff10, // full width
];

export function toEnglishDigits(text) {
  return Array.from(text, (char) => {
    const code = char.codePointAt(0);
    const zero = ZEROS.find((start) => code >= start && code <= start + 9);
    return zero === undefined ? char : String(code - zero);
  }).join("");
}

function fromHundredths(total) {
  const cents = String(total % 100).padStart(2, "0").replace(/0+$/, "");
  const whole = Math.floor(total / 100);
  return cents ? `${whole}.${cents}` : String(whole);
}

function toHundredths(whole, top, bottom) {
  return whole * 100 + Math.floor((top * 200 + bottom) / (2 * bottom)); // halves round up
}

/**
 * "15.5", "15,5", "15 1/2", "15½" and "१५.५" all give "15.5".
 * Gives null for anything unclear, so the page asks the tailor and never guesses.
 * At most two decimals are kept: 15 3/8 is 15.375 and gives "15.38".
 */
export function parseNumber(input) {
  const text = toEnglishDigits(String(input))
    .replace(/[½¼¾⅛⅜⅝⅞]/g, (char) => ` ${FRACTIONS[char]}`)
    .replace(/\u2044/g, "/") // the special fraction slash
    .replace(/\u066b/g, ".") // the Arabic decimal point
    .trim();

  let total = null;
  const decimal = text.match(/^(\d{0,4})(?:([.,])(\d{1,3}))?$/);
  const fraction = text.match(/^(?:(\d{1,4})(?:\s+|\s*-\s*))?(\d{1,2})\s*\/\s*(\d{1,2})$/);
  if (decimal && (decimal[1] || decimal[3])) {
    const [, whole, mark, digits = ""] = decimal;
    if (mark === "," && digits.length === 3) return null; // is "1,000" one, or a thousand?
    total = toHundredths(Number(whole), Number(digits), 10 ** digits.length);
  } else if (fraction) {
    const [, whole = "0", top, bottom] = fraction;
    // "151/2" could be 15 1/2 with the space forgotten, so only true fractions are read.
    if (![2, 4, 8, 16].includes(Number(bottom)) || Number(top) >= Number(bottom)) return null;
    total = toHundredths(Number(whole), Number(top), Number(bottom));
  }
  return total && total <= 999999 ? fromHundredths(total) : null; // a size of 0 is not a size
}

/**
 * A price: "1200", "1,200" and "1,20,000.50" are read. A comma followed by three digits can only
 * separate thousands here, because a price has at most two decimals. Gives null for anything unclear.
 */
export function parsePrice(input) {
  const text = toEnglishDigits(String(input)).trim();
  if (!/^(\d{1,8}|\d{1,3}(,\d{2,3})*,\d{3})(\.\d{1,2})?$/.test(text)) return null;
  const [whole, digits] = text.replaceAll(",", "").split(".");
  if (whole.length > 8) return null;
  return digits ? `${Number(whole)}.${digits}` : String(Number(whole));
}

/**
 * The nearest eighth of an inch, to show beside a size: "15.38" gives
 * { text: "15⅜", exact: true }. exact is false when the size lies between two eighths.
 * Gives null when there is nothing to add, as for "15".
 */
export function nearestEighth(value) {
  const [whole, digits = ""] = String(value).split(".");
  const hundredths = Number(digits.padEnd(2, "0"));
  if (!hundredths) return null;
  const eighths = Math.round((hundredths * 8) / 100);
  const exact = toHundredths(0, eighths, 8) === hundredths;
  const inches = Number(whole) + (eighths === 8 ? 1 : 0);
  return { text: `${inches || ""}${EIGHTHS[eighths % 8]}` || "0", exact };
}
