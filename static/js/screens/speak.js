// Speaking an order: one tap to start, one tap to stop. The recording stays in this page's memory
// until it has been read, so that nobody has to speak twice because the internet was slow.

import { api } from "../api.js";
import { askFirst, el, heading, icon, loadInto, notice } from "../dom.js";
import { draftFromVoice } from "../draft.js";
import { errorText, t } from "../i18n.js";
import { cannotRecord, clock, startRecording } from "../recorder.js";
import { go, session } from "../session.js";
import { dropDraft, dropRecording, findDraft, findRecording, keepDraft, keepRecording, newId } from "../storage.js";

const WARN_SECONDS = 15; // before the time limit
const SHORTEST = 1; // seconds. Less is a double tap, not an order
const ANSWER_TIME = 5 * 60 * 1000; // reading a long recording can take minutes on a slow computer

export const speakScreen = () => loadInto(heading(t("speak.title")), async (content) => {
  const [{ max_seconds: limit }, lists] = await Promise.all([api("GET", "/voice/limits"), api("GET", "/garments")]);
  speak(content, limit, lists);
});

function speak(content, limit, lists) {
  const owner = session.profile.id;
  const button = (name, image, onclick, kind) =>
    el("button", { type: "button", class: kind, onclick }, icon(image), t(name));
  const typeLink = () => el("a", { class: "button", href: "#/new" }, icon("type"), t("speak.type_instead"));

  /** Shows one state of the screen. The first button takes the focus, except on the first drawing. */
  function draw(focus, ...parts) {
    content.replaceChildren(el("section", { class: "card speak-card" }, parts.flat().filter(Boolean)));
    if (focus) content.querySelector("button, a.button")?.focus({ preventScroll: true });
  }

  function ready(message = null, focus = true) {
    draw(focus, message && notice(message),
      findDraft("check", owner) && el("p", {}, el("a", { class: "button", href: "#/check" }, icon("type"), t("speak.open_unfinished"))),
      button("speak.start", "mic", begin, "mic-button"),
      el("p", {}, el("strong", {}, t("speak.hint"))),
      el("p", { class: "example" }, t("speak.example")),
      el("p", { class: "hint" }, t("speak.tell_customer")),
      typeLink());
  }

  async function begin() {
    // One spoken order at a time. An unfinished one is given up only if the tailor says so.
    if (findDraft("check", owner)) {
      if (!await askFirst(t("speak.replace_ask"), t("speak.replace"))) return;
      dropDraft("check");
    }
    const problem = cannotRecord();
    if (problem) {
      ready(t(`mic.${problem}`));
      return;
    }
    draw(false, el("p", { role: "status" }, t("speak.asking")));
    try {
      let tell;
      const ended = new Promise((resolve) => { tell = resolve; });
      const recording = await startRecording(tell);
      if (content.isConnected) follow(recording, ended);
      else recording.stop(); // the tailor left while the phone was asking
    } catch (code) {
      if (typeof code !== "string") throw code;
      ready(t(`mic.${code}`));
    }
  }

  function follow(recording, ended) {
    let paused = false;
    let full = false;
    const time = el("strong", { class: "time" }, clock(0));
    const state = el("span", {}, t("speak.recording"));
    const warning = el("p", { class: "notice bad", hidden: true }, icon("clock"), el("span", {}, t("speak.ending_soon", { seconds: WARN_SECONDS })));
    const alarm = el("div", { "aria-live": "assertive" });
    const live = el("p", { class: "live", role: "status" }, el("span", { class: "dot" }), state);
    const pause = el("button", { type: "button", onclick: () => {
      paused = !paused;
      if (paused) recording.pause();
      else recording.resume();
      state.textContent = t(paused ? "speak.paused" : "speak.recording");
      live.classList.toggle("paused", paused);
      pause.replaceChildren(icon(paused ? "mic" : "pause"), t(paused ? "speak.resume" : "speak.pause"));
    } }, icon("pause"), t("speak.pause"));
    draw(false, live, el("p", {}, time, ` / ${clock(limit)}`), alarm,
      button("speak.stop", "stop", () => recording.stop(), "mic-button stop"), pause,
      el("p", { class: "example" }, t("speak.example")));
    content.querySelector(".stop").focus({ preventScroll: true });

    const askBeforeClosing = (event) => event.preventDefault();
    const leave = () => recording.stop(); // the mic never stays on behind another screen
    window.addEventListener("beforeunload", askBeforeClosing);
    window.addEventListener("hashchange", leave);
    const timer = setInterval(() => {
      const seconds = recording.seconds();
      time.textContent = clock(seconds);
      if (warning.hidden && seconds >= limit - WARN_SECONDS) {
        warning.hidden = false;
        alarm.append(warning);
      }
      if (seconds < limit) return;
      full = true;
      recording.stop();
    }, 100);
    ended.then((result) => {
      clearInterval(timer);
      window.removeEventListener("beforeunload", askBeforeClosing);
      window.removeEventListener("hashchange", leave);
      finished(result, full);
    });
  }

  function finished({ blob, seconds, why }, full) {
    if (!blob.size || seconds < SHORTEST) {
      if (content.isConnected) ready(t("speak.too_short"));
      return;
    }
    keepRecording({ owner, blob, seconds });
    if (!content.isConnected) return; // offered again when the tailor comes back
    if (why === "stop" && !full) send();
    else kept(t(full ? "speak.limit_reached" : "speak.interrupted"));
  }

  /** The recording is safe, and the tailor decides what to do with it. */
  function kept(message, kind = "bad", focus = true) {
    const { seconds } = findRecording(owner);
    draw(focus, notice(message, kind),
      button("speak.send", "done", send, "main"),
      el("p", { class: "hint" }, t("speak.length", { time: clock(seconds) })),
      el("div", { class: "buttons" }, button("speak.again", "mic", begin), typeLink()));
  }

  async function send() {
    const recording = findRecording(owner);
    draw(false, el("p", { class: "working", role: "status" }, t("speak.working")),
      el("p", { class: "hint" }, t("speak.working_hint")));
    const form = new FormData();
    form.append("audio", recording.blob, "order");
    let answer;
    try {
      answer = await api("POST", "/voice/draft", form, { timeout: ANSWER_TIME });
    } catch (error) {
      if (content.isConnected) kept(errorText(error));
      return;
    }
    if (!content.isConnected) return; // still kept, so nothing is lost
    if (answer.status === "no_speech") {
      dropRecording();
      ready(t("speak.no_speech"));
      return;
    }
    keepDraft("check", owner, draftFromVoice(answer, lists, session.profile.default_unit, newId()));
    dropRecording(); // only now, when its words are safe
    go("check", { replace: true });
  }

  if (findRecording(owner)) kept(t("speak.still_here"), "good", false);
  else ready(null, false);
}
