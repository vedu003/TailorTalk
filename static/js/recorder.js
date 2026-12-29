// Records from the microphone. Keeps what was recorded even if the phone stops it halfway.

const KINDS = ["audio/webm;codecs=opus", "audio/mp4"]; // Android and laptops, then iPhones

const REFUSALS = { // the browser's name for the problem -> ours
  NotAllowedError: "mic_refused",
  NotFoundError: "mic_missing",
  NotReadableError: "mic_busy",
};

/** Adds up the time that was really recorded, without the pauses. */
export class Stopwatch {
  constructor(now = () => performance.now()) {
    this.now = now;
    this.before = 0;
    this.since = null;
  }
  start() { this.since ??= this.now(); }
  stop() {
    this.before = this.milliseconds();
    this.since = null;
  }
  milliseconds() { return this.before + (this.since === null ? 0 : this.now() - this.since); }
  seconds() { return this.milliseconds() / 1000; }
}

/** 75 -> "1:15" */
export const clock = (seconds) => {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
};

/** Why this page cannot record at all, or null. */
export function cannotRecord() {
  if (!window.isSecureContext) return "mic_needs_https";
  return navigator.mediaDevices?.getUserMedia && window.MediaRecorder ? null : "mic_unsupported";
}

/**
 * Asks for the microphone and starts. Throws a problem code such as "mic_refused".
 * ended({ blob, seconds, why }) is called once. why is "stop", or "interrupted" when the phone or
 * browser ended it by itself.
 */
export async function startRecording(ended) {
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true },
    });
  } catch (error) {
    throw REFUSALS[error.name] ?? "mic_failed";
  }
  const release = () => stream.getTracks().forEach((track) => track.stop());
  const parts = [];
  const watch = new Stopwatch();
  let recorder;
  let why = "interrupted"; // unless stop() is called
  try {
    const kind = KINDS.find((one) => MediaRecorder.isTypeSupported(one));
    recorder = new MediaRecorder(stream, { ...(kind && { mimeType: kind }), audioBitsPerSecond: 48000 });
    recorder.addEventListener("dataavailable", (event) => { if (event.data.size) parts.push(event.data); });
    recorder.addEventListener("stop", () => {
      watch.stop();
      release();
      lock.release();
      ended({ blob: new Blob(parts, { type: recorder.mimeType }), seconds: watch.seconds(), why });
    });
    recorder.start(1000); // hands over a part every second, so that little is lost if it is cut off
  } catch {
    release();
    throw "mic_failed";
  }
  const finish = () => { if (recorder.state !== "inactive") recorder.stop(); };
  // A phone call mutes the microphone. Going on would record silence without anyone noticing.
  const [track] = stream.getAudioTracks();
  track.addEventListener("ended", finish);
  track.addEventListener("mute", finish);
  recorder.addEventListener("error", finish);
  watch.start();
  const lock = keepScreenOn();
  return {
    seconds: () => watch.seconds(),
    stop: () => { why = "stop"; finish(); },
    pause: () => { if (recorder.state === "recording") { recorder.pause(); watch.stop(); } },
    resume: () => { if (recorder.state === "paused") { recorder.resume(); watch.start(); } },
  };
}

/** Stops the screen from going dark, where the phone allows it. */
function keepScreenOn() {
  let held = null;
  let wanted = true;
  const ask = async () => {
    if (!wanted || document.visibilityState !== "visible") return;
    try {
      held = await navigator.wakeLock?.request("screen");
      if (!wanted) held?.release();
    } catch { /* the phone may refuse, for example when its battery is low */ }
  };
  document.addEventListener("visibilitychange", ask); // the phone drops it whenever the page is hidden
  ask();
  return {
    release() {
      wanted = false;
      document.removeEventListener("visibilitychange", ask);
      held?.release().catch(() => {});
    },
  };
}
