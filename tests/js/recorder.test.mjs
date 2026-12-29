import assert from "node:assert/strict";
import { test } from "node:test";

import { clock, Stopwatch } from "../../static/js/recorder.js";
import { dropAllDrafts, findRecording, keepRecording } from "../../static/js/storage.js";

test("pauses are not counted", () => {
  let now = 1000;
  const watch = new Stopwatch(() => now);
  watch.start();
  now += 5000;
  watch.stop();
  now += 60000;
  watch.stop(); // stopping while paused changes nothing
  assert.equal(watch.seconds(), 5);
  watch.start();
  now += 2500;
  assert.equal(watch.seconds(), 7.5);
});

test("the time is easy to read", () => {
  assert.deepEqual([0, 9.9, 75, 180].map(clock), ["0:00", "0:09", "1:15", "3:00"]);
});

test("a recording is only for the tailor who made it", () => {
  keepRecording({ owner: "a", seconds: 5 });
  assert.equal(findRecording("a").seconds, 5);
  assert.equal(findRecording("b"), null);
  assert.equal(findRecording("a"), null);
  keepRecording({ owner: "a", seconds: 5 });
  dropAllDrafts();
  assert.equal(findRecording("a"), null);
});
