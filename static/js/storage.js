// Keeps unfinished orders in this tab, so that a refresh or a lost login does not lose them.
// The browser forgets them when the tab closes. Each belongs to one tailor.

const PREFIX = "tt_draft:";

export function keepDraft(route, owner, draft) {
  try {
    sessionStorage.setItem(PREFIX + route, JSON.stringify({ owner, draft }));
  } catch { /* not kept over a refresh, but the form still works */ }
}

export function findDraft(route, owner) {
  try {
    const kept = JSON.parse(sessionStorage.getItem(PREFIX + route));
    if (kept?.owner === owner) return kept.draft;
  } catch { /* unreadable: treat it as not there */ }
  dropDraft(route);
  return null;
}

export function dropDraft(route) {
  try {
    sessionStorage.removeItem(PREFIX + route);
  } catch { /* nothing was kept */ }
}

export function dropAllDrafts() {
  try {
    for (const key of Object.keys(sessionStorage)) if (key.startsWith(PREFIX)) sessionStorage.removeItem(key);
  } catch { /* nothing was kept */ }
}

/** crypto.randomUUID exists only on https and localhost, so this makes the same kind of id. */
export function newId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}
