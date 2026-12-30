// Photos of a garment: choose, shrink, send one by one, show and delete.
//
// On a saved order a photo is sent at once. On the order form it is only "chosen", and sent after the
// order is saved. Each photo in waitingPhotos has a key: the id of its garment, or on a form the route and
// the garment's uid. Its state goes preparing -> chosen (only on a form) -> waiting -> sending, then it
// leaves the list, or becomes failed.

import { api } from "./api.js";
import { askFirst, el, icon, notice } from "./dom.js";
import { selectField } from "./form.js";
import { errorText, t } from "./i18n.js";
import { session } from "./session.js";
import { forgetPhoto, newId, waitingPhotos } from "./storage.js";

const MOST = 6; // for each garment
const LONGEST_SIDE = 1600;
const GOOD_SIZE = 400 * 1024; // bytes. A larger one is made again with less detail
const SEND_TIME = 60 * 1000;
const TYPES = ["design", "fabric", "reference"];

// Sending

/** A smaller JPEG, turned the right way up. Throws when the file is not a photo. */
export async function shrink(file) {
  const address = URL.createObjectURL(file);
  try {
    const picture = new Image();
    picture.src = address;
    await picture.decode();
    const scale = Math.min(1, LONGEST_SIDE / Math.max(picture.naturalWidth, picture.naturalHeight));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(picture.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(picture.naturalHeight * scale));
    const paint = canvas.getContext("2d");
    paint.fillStyle = "white"; // behind see-through parts
    paint.fillRect(0, 0, canvas.width, canvas.height);
    paint.drawImage(picture, 0, 0, canvas.width, canvas.height);
    const make = (quality) => new Promise((resolve) => { canvas.toBlob(resolve, "image/jpeg", quality); });
    const good = await make(0.82);
    const small = good?.size > GOOD_SIZE ? await make(0.6) : good;
    if (!small) throw new Error("no picture");
    return small;
  } finally {
    URL.revokeObjectURL(address);
  }
}

const shown = new Map(); // key -> its photo part on the screen now
const waitingFor = (key) => waitingPhotos.filter((one) => one.key === key && one.owner === session.profile?.id);
const askBeforeClosing = (event) => { if (waitingPhotos.length) event.preventDefault(); };

let sending = false;
/** Sends what waits, one by one. It goes on while the tailor looks at another screen. */
async function sendWaiting() {
  if (sending) return;
  sending = true;
  try {
    for (let one; (one = waitingPhotos.find(({ state, owner }) => state === "waiting" && owner === session.profile?.id));) {
      one.state = "sending";
      shown.get(one.key)?.draw();
      try {
        if (!one.key) placePhotos(await api("GET", `/orders/${one.place.order}`));
        if (!one.key) throw Object.assign(new Error("no place"), { code: "item_not_found" });
        const form = new FormData();
        form.append("photo", one.blob, "picture");
        const saved = await api("POST", `/items/${one.key}/photos?id=${one.id}&type=${one.type}`, form, { timeout: SEND_TIME });
        forgetPhoto(one);
        justSent.push({ key: one.key, photo: saved, at: performance.now() });
        justSent.splice(0, justSent.length - 20); // only the newest can matter
        shown.get(one.key)?.add(saved);
      } catch (error) {
        one.state = "failed";
        one.problem = errorText(error);
      }
      shown.get(one.key)?.draw();
    }
  } finally {
    sending = false;
  }
}

// From the form to the saved order

const formKey = (route, item) => `${route}/${item.uid}`;
export const chosenCount = (route, item) => waitingFor(formKey(route, item)).length;

/** Waits until the chosen photos are ready. Gives the garment that had a wrong file, if there is one. */
export async function wrongPhoto(route, items) {
  const all = items.flatMap((item) => waitingFor(formKey(route, item)).map((one) => ({ item, one })));
  await Promise.all(all.map(({ one }) => one.ready));
  return all.find(({ one }) => one.state === "wrong")?.item ?? null;
}

/** The order was saved with these garments, in this order. Their chosen photos can now be sent. */
export function sendChosen(route, orderId, items) {
  const garments = items.map(({ garment }) => garment);
  items.forEach((item, index) => {
    for (const one of waitingFor(formKey(route, item))) {
      // A new garment got its id on the server. Its place in the order tells which one it is.
      Object.assign(one, { route: null, state: "waiting", key: item.id, place: item.id ? null : { order: orderId, index, garments } });
    }
  });
  sendWaiting();
}

/** Finds the ids of new garments. If the order no longer has the garments that were saved, nothing is guessed. */
function placePhotos(order) {
  for (const one of waitingPhotos.filter(({ place }) => place?.order === order.id)) {
    const same = order.items.length === one.place.garments.length
      && order.items.every(({ garment }, index) => garment === one.place.garments[index]);
    if (same) Object.assign(one, { key: order.items[one.place.index].id, place: null });
  }
}

const justSent = []; // photos that reached the server while an order was being loaded

/** A saved order, with the photos that arrive while it loads. */
export async function loadOrder(id) {
  const start = performance.now();
  const order = await api("GET", `/orders/${id}`);
  placePhotos(order);
  for (const { key, photo, at } of justSent) {
    const item = at >= start && order.items.find((one) => one.id === key);
    if (item && !item.photos.some((one) => one.id === photo.id)) item.photos.push(photo);
  }
  const lost = waitingPhotos.filter(({ place }) => place?.order === order.id);
  lost.forEach(forgetPhoto);
  return { order, lostPhotos: lost.length };
}

// Showing

/**
 * The photos of one garment, and the buttons to add more.
 * start: what a new photo needs besides its key. next: its state once it is ready. taken: how many are saved.
 * changed: a photo was added or left out here. before: what to show before the waiting photos.
 */
function photoBox({ id, key, start, next, taken, changed, before = () => [] }) {
  const problem = el("div", { "aria-live": "polite" });
  const grid = el("ul", { class: "photos" });
  const type = selectField(`photo-type-${id}`, t("photo.type"), TYPES.map((one) => [one, t(`photo.type_${one}`)]), "design");
  const adding = el("div", {}, type, el("div", { class: "buttons" },
    // Only phones and tablets can open the camera from here.
    picker("camera", "photo.take", { capture: "environment" }, "touch-only"),
    picker("add", "photo.choose", { multiple: true })));
  const full = el("p", { class: "hint" }, t("photo.most", { most: MOST }));

  function picker(image, name, options, kind) {
    const input = el("input", { type: "file", accept: "image/*", hidden: true, "aria-label": t(name), ...options });
    input.addEventListener("change", () => {
      const files = [...input.files];
      input.value = ""; // so that the same file can be chosen again
      choose(files);
    });
    return el("span", { class: kind }, input,
      el("button", { type: "button", onclick: () => input.click() }, icon(image), t(name)));
  }

  const room = () => MOST - taken() - waitingFor(key).length;

  function choose(files) {
    const space = Math.max(0, room());
    problem.replaceChildren(...(files.length > space ? [notice(t("error.too_many_photos"))] : []));
    // They are in the list from the start, so that none is lost if the tailor goes to another screen now.
    const chosen = files.slice(0, space).map((file) => ({ id: newId(), owner: session.profile.id, key, route: null,
      place: null, type: type.querySelector("select").value, file, blob: null, preview: null, state: "preparing", problem: null, ...start }));
    if (!chosen.length) return;
    waitingPhotos.push(...chosen);
    window.addEventListener("beforeunload", askBeforeClosing);
    let last = Promise.resolve();
    for (const one of chosen) last = one.ready = last.then(() => prepare(one)); // one by one: a phone has little memory
    draw();
    changed();
  }

  async function prepare(one) {
    try {
      one.blob = await shrink(one.file);
    } catch {
      one.state = "wrong";
    }
    one.file = null;
    if (!waitingPhotos.includes(one)) return; // left out, or the form was cleared
    const now = shown.get(key); // the garment may have been drawn again since
    if (one.state === "wrong") {
      forgetPhoto(one);
      now.wrong();
    } else {
      one.preview = URL.createObjectURL(one.blob);
      one.state = next;
    }
    now.draw();
    if (next === "waiting") sendWaiting();
  }

  function draw() {
    grid.replaceChildren(...before(), ...waitingFor(key).map(waitingPhoto));
    grid.hidden = !grid.children.length;
    adding.hidden = room() <= 0;
    full.hidden = !adding.hidden;
  }

  function waitingPhoto(one) {
    const image = one.preview ? el("img", { src: one.preview, alt: t(`photo.type_${one.type}`) }) : el("span");
    const leaveOut = el("button", { type: "button", onclick: () => { forgetPhoto(one); draw(); changed(); } }, t("photo.leave_out"));
    if (one.state === "chosen") {
      return el("li", { class: "waiting chosen-photo" }, image, el("div", {}, el("p", {}, t(`photo.type_${one.type}`)), leaveOut));
    }
    if (one.state === "failed") {
      return el("li", { class: "waiting" }, image, el("div", {}, notice(`${t("photo.failed")} ${one.problem}`),
        el("div", { class: "buttons" },
          el("button", { type: "button", onclick: () => { one.state = "waiting"; draw(); sendWaiting(); } }, t("common.retry")),
          leaveOut)));
    }
    return el("li", { class: "waiting" }, image,
      el("p", { class: "hint", role: "status" }, t(one.state === "preparing" ? "common.wait" : "photo.sending")));
  }

  shown.set(key, { draw, add: () => {}, wrong: () => { problem.replaceChildren(notice(t("error.bad_photo"))); changed(); } });
  return { problem, draw, parts: [grid, problem, adding, full] };
}

/** Photos on the order form. item.photos_... are described in draft.js. */
export function chosenPhotosPart({ route, item, changed }) {
  const lost = el("div");
  const drawLost = () => lost.replaceChildren(...(item.photos_lost ? [notice(t("photo.lost", { count: item.photos_lost }))] : []));
  const box = photoBox({
    id: item.uid, key: formKey(route, item), start: { route }, next: "chosen", taken: () => item.photos_saved,
    changed: () => {
      const count = chosenCount(route, item);
      if (count > item.photos_chosen) item.photos_lost = 0; // chosen again
      item.photos_chosen = count;
      drawLost();
      changed();
    },
  });
  box.draw();
  drawLost();
  return el("details", { open: Boolean(item.photos_chosen || item.photos_lost), "data-field": `photos-${item.uid}` },
    el("summary", {}, t("photo.title")),
    el("p", { class: "hint" }, t("photo.after_save")),
    item.photos_saved ? el("p", { class: "hint" }, t("photo.saved_count", { count: item.photos_saved })) : null,
    lost, ...box.parts);
}

/** The photos of one saved garment. item.photos came with the order. */
export function photosPart(item, orderId) {
  const { problem, draw, parts } = photoBox({
    id: item.id, key: item.id, start: {}, next: "waiting", taken: () => item.photos.length, changed: () => {},
    before: () => item.photos.map(savedPhoto),
  });

  /** The picture, or words in its place. Its link stops working after an hour, so it is renewed once. */
  function picture(photo, name) {
    const image = el("img", { alt: name });
    const words = el("span", { class: "hint", hidden: true }, t("photo.not_shown"));
    const show = (url) => {
      image.hidden = !url;
      words.hidden = Boolean(url);
      if (url) image.src = url;
    };
    let renewed = false;
    image.addEventListener("error", async () => {
      show(null);
      if (renewed) return;
      renewed = true;
      try {
        const order = await api("GET", `/orders/${orderId}`);
        const fresh = order.items.flatMap((one) => one.photos).find(({ id }) => id === photo.id);
        photo.url = fresh?.url ?? null;
        show(photo.url);
      } catch { /* the words stay in its place */ }
    });
    show(photo.url);
    return [image, words];
  }

  function savedPhoto(photo) {
    const name = t(`photo.type_${photo.type}`);
    return el("li", {}, el("button", { type: "button", class: "photo", "aria-label": t("photo.open", { type: name }), onclick: () => open(photo, name) },
      picture(photo, name)), el("span", { class: "hint" }, name));
  }

  function open(photo, name) {
    const dialog = el("dialog", { class: "photo-view", "aria-label": name },
      picture(photo, name),
      el("div", { class: "buttons" },
        el("button", { type: "button", onclick: () => dialog.close() }, t("photo.close")),
        el("button", { type: "button", class: "danger", onclick: () => dialog.close("delete") }, icon("remove"), t("photo.delete"))));
    dialog.addEventListener("close", async () => {
      dialog.remove();
      if (dialog.returnValue !== "delete" || !await askFirst(t("photo.delete_ask"), t("photo.delete"), "danger")) return;
      problem.replaceChildren();
      try {
        await api("DELETE", `/photos/${photo.id}`);
      } catch (error) {
        if (error.code !== "not_found") { // else it was already deleted on another phone
          problem.replaceChildren(notice(errorText(error)));
          return;
        }
      }
      item.photos = item.photos.filter((other) => other !== photo);
      draw();
    });
    document.getElementById("screen").append(dialog);
    dialog.showModal();
  }

  shown.get(item.id).add = (photo) => { if (!item.photos.some(({ id }) => id === photo.id)) item.photos.push(photo); };
  draw();
  return el("div", {}, el("h3", {}, t("photo.title")), ...parts);
}
