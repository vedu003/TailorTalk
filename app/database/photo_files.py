"""The photo files in Supabase's private storage. The photos table holds only their paths.

Removing a row does not remove its file. So whoever deletes something with photos first collects the
paths, then deletes the rows, and then the files.
"""

import logging
import uuid

import httpx
from storage3.utils import StorageException

from app.core.auth import Tailor

log = logging.getLogger("tailortalk")

BUCKET = "order-photos"
LINK_SECONDS = 60 * 60


def new_path(tailor: Tailor, order_id: str, photo_id: uuid.UUID) -> str:
    """The first folder must be the tailor's id: the storage rules check it."""
    return f"{tailor.id}/{order_id}/{photo_id}.jpg"


def store(tailor: Tailor, path: str, photo: bytes) -> None:
    # upsert: the same photo may be sent again when no answer reached the phone
    tailor.db.storage.from_(BUCKET).upload(path, photo, {"content-type": "image/jpeg", "upsert": "true"})


def links(tailor: Tailor, paths: list[str]) -> dict[str, str]:
    """Links that work for an hour. A photo without one is left out, so that the order still opens."""
    if not paths:
        return {}
    try:
        signed = tailor.db.storage.from_(BUCKET).create_signed_urls(paths, LINK_SECONDS)
    except (StorageException, httpx.RequestError, ValueError) as error:
        log.error("photo links failed type=%s", type(error).__name__)
        return {}
    return {one["path"]: one["signedURL"] for one in signed if not one["error"]}


def remove(tailor: Tailor, paths: list[str]) -> None:
    """Never fails: the rows are already gone. A path that stays is logged. It holds only ids."""
    if not paths:
        return
    try:
        removed = {file["name"] for file in tailor.db.storage.from_(BUCKET).remove(paths)}
    except (StorageException, httpx.RequestError, ValueError):
        removed = set()
    if left := sorted(set(paths) - removed):
        log.error("photo files not deleted: %s", " ".join(left))


def paths_of_order(tailor: Tailor, order_id: uuid.UUID) -> list[str]:
    rows = (
        tailor.db.table("photos").select("path,item:order_items!inner(order_id)")
        .eq("item.order_id", str(order_id)).execute().data
    )
    return [row["path"] for row in rows]


def paths_of_customer(tailor: Tailor, customer_id: uuid.UUID) -> list[str]:
    rows = (
        tailor.db.table("photos").select("path,item:order_items!inner(order:orders!inner(customer_id))")
        .eq("item.order.customer_id", str(customer_id)).execute().data
    )
    return [row["path"] for row in rows]
