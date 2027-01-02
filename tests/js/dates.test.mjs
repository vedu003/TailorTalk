import assert from "node:assert/strict";
import { test } from "node:test";

import { dueWhen, showDate, showMonth, todayIn } from "../../static/js/dates.js";
import { allowedScreen } from "../../static/js/session.js";

test("today is the tailor's day, not London's", () => {
  const lateEvening = new Date("2026-12-28T19:00:00Z"); // already 00:30 on the 29th in India
  assert.equal(todayIn("Asia/Kolkata", lateEvening), "2026-12-29");
  assert.equal(todayIn("UTC", lateEvening), "2026-12-28");
});

test("when an order is due", () => {
  const cases = { "2026-12-30": "overdue", "2026-12-31": "today", "2027-01-01": "tomorrow", "2027-01-02": "later" };
  for (const [date, when] of Object.entries(cases)) assert.equal(dueWhen(date, "2026-12-31"), when);
  assert.equal(dueWhen(null, "2026-12-31"), "none");
});

test("dates show the weekday, and the year only when it differs", () => {
  assert.match(showDate("2026-12-25", "2026-12-28", "en-IN"), /^Fri,? 25 Dec$/);
  assert.match(showDate("2027-01-01", "2026-12-28", "en-IN"), /2027/);
});

test("a month is written with its year", () => {
  assert.equal(showMonth("2027-01-31", "en-IN"), "January 2027");
  assert.match(showMonth("2026-12-01", "hi-IN"), /2026/);
});

test("which screen may be shown", () => {
  const out = { loggedIn: false, profile: null, resetToken: null };
  const setup = { ...out, loggedIn: true };
  const ready = { ...setup, profile: {} };
  assert.equal(allowedScreen("home", out), "login");
  assert.equal(allowedScreen("signup", out), "signup");
  assert.equal(allowedScreen("reset", out), "login");
  assert.equal(allowedScreen("reset", { ...ready, resetToken: "x" }), "reset");
  assert.equal(allowedScreen("home", setup), "settings");
  assert.equal(allowedScreen("login", ready), "home");
  assert.equal(allowedScreen("toString", ready), "home");
  const id = "11111111-1111-4111-8111-111111111111";
  for (const name of ["order", "edit", "customer", "new"]) {
    assert.equal(allowedScreen(`${name}/${id}`, ready), `${name}/${id}`);
    assert.equal(allowedScreen(`${name}/../auth`, ready), "home");
    assert.equal(allowedScreen(`${name}/${id}`, out), "login");
  }
  assert.equal(allowedScreen("order", ready), "home");
  assert.equal(allowedScreen("new", ready), "new");
  assert.equal(allowedScreen("orders", ready), "orders");
});
