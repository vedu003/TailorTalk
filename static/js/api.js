// Talks to the TailorTalk server. This is the only file that does.

export class ApiError extends Error {
  constructor(code, fields = {}) {
    super(code);
    this.code = code; // the screens translate this
    this.fields = fields;
  }
}

let loggedOut = () => {};

/** Says what to do when the login has really ended. */
export function whenLoggedOut(action) {
  loggedOut = action;
}

async function send(method, path, body, { timeout = 30000 } = {}) {
  const file = body instanceof FormData; // the browser then writes the Content-Type itself
  let response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: { "X-Requested-With": "TailorTalk", ...(!file && { "Content-Type": "application/json" }) },
      body: body === undefined || file ? body : JSON.stringify(body),
      signal: AbortSignal.timeout(timeout),
    });
  } catch {
    throw new ApiError("offline");
  }
  if (response.status === 204) return null;
  const answer = await response.json().catch(() => null);
  if (response.ok && answer !== null) return answer;
  throw new ApiError(answer?.error?.code ?? "server_error", answer?.error?.fields);
}

// The short login lasts about an hour. When it runs out, it is renewed once, and every request
// that is waiting shares that one renewal.
let renewing = null;
let renewals = 0;
async function renewLogin(renewalsBefore) {
  if (renewals > renewalsBefore) return; // renewed while this request was on its way
  renewing ??= send("POST", "/auth/refresh")
    .then(() => { renewals += 1; })
    .finally(() => { renewing = null; });
  await renewing;
}

export async function api(method, path, body, options) {
  const renewalsBefore = renewals;
  try {
    return await send(method, path, body, options);
  } catch (error) {
    if (error.code !== "not_logged_in" || path.startsWith("/auth/")) throw error;
  }
  try {
    await renewLogin(renewalsBefore);
    return await send(method, path, body, options);
  } catch (error) {
    if (error.code === "not_logged_in") loggedOut();
    throw error;
  }
}
