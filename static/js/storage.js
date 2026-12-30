// Keeps unfinished orders in this tab, so that a refresh or a lost login does not lose them.
// The browser forgets them when the tab closes. Each belongs to one tailor.

const PREFIX = "tt_draft5:"; // raise the number when drafts change shape: older ones are then ignored
const here = new Map(); // used when the browser forbids sessionStorage

export function keepDraft(route, owner, draft) {
  try {
    sessionStorage.setItem(PREFIX + route, JSON.stringify({ owner, draft }));
  } catch {
    here.set(route, { owner, draft }); // not kept over a refresh, but over a look at another screen
  }
}

export function findDraft(route, owner) {
  try {
    const kept = here.get(route) ?? JSON.parse(sessionStorage.getItem(PREFIX + route));
    if (kept?.owner === owner) return kept.draft;
  } catch { /* unreadable: treat it as not there */ }
  dropDraft(route);
  return null;
}

export function dropDraft(route) {
  waitingPhotos.filter((one) => one.route === route).forEach(forgetPhoto);
  here.delete(route);
  try {
    sessionStorage.removeItem(PREFIX + route);
  } catch { /* nothing was kept */ }
}

export function dropAllDrafts() {
  dropRecording();
  [...waitingPhotos].forEach(forgetPhoto);
  here.clear();
  try {
    for (const key of Object.keys(sessionStorage)) if (key.startsWith(PREFIX)) sessionStorage.removeItem(key);
  } catch { /* nothing was kept */ }
}

// A recording is kept only in this page's memory. A refresh or closing the page forgets it.
let recording = null;

export const keepRecording = (one) => { recording = one; };
export const dropRecording = () => { recording = null; };
export function findRecording(owner) {
  if (recording?.owner !== owner) dropRecording(); // somebody else has logged in
  return recording;
}

// Photos that are not on the server yet, also only in this page's memory. See photos.js.
// Those chosen on an order form have its route, and go away with its draft.
export const waitingPhotos = [];

export function forgetPhoto(one) {
  if (one.preview) URL.revokeObjectURL(one.preview);
  const place = waitingPhotos.indexOf(one);
  if (place >= 0) waitingPhotos.splice(place, 1);
}

/** crypto.randomUUID exists only on https and localhost, so this makes the same kind of id. */
export function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}
