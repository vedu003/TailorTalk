// Dates are plain "2027-01-01" texts, in the tailor's own time zone.

export function todayIn(timezone, now = new Date()) {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-US", { timeZone: timezone, year: "numeric", month: "2-digit", day: "2-digit" })
      .formatToParts(now).map(({ type, value }) => [type, value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
}

/** Whether a delivery is "none", "overdue", "today", "tomorrow" or "later". */
export function dueWhen(date, today) {
  if (!date) return "none";
  const days = (Date.parse(date) - Date.parse(today)) / 86400000;
  if (days < 0) return "overdue";
  return ["today", "tomorrow"][days] ?? "later";
}

/** "Fri, 1 Jan", with the year only when it is not this year. */
export function showDate(date, today, locale) {
  const options = { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" };
  if (date.slice(0, 4) !== today.slice(0, 4)) options.year = "numeric";
  return new Intl.DateTimeFormat(locale, options).format(new Date(date));
}

/** "January 2027", for the heading above the orders of a month. */
export const showMonth = (date, locale) =>
  new Intl.DateTimeFormat(locale, { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(date));

/** The time zone of this phone or laptop. Chrome still uses the old name of India's. */
export function deviceTimezone() {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return !zone || zone === "Asia/Calcutta" ? "Asia/Kolkata" : zone;
}
