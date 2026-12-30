"""Photos of a garment: add and delete. An order brings its photos with it, see orders.py."""

import uuid

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool
from postgrest.exceptions import APIError

from app.core.auth import CurrentTailor, Tailor
from app.database import photo_files
from app.database.models import Photo, PhotoType
from app.helpers.errors import AppError, not_found
from app.helpers.photos import clean_photo
from app.helpers.uploads import read_file

router = APIRouter(prefix="/api", tags=["photos"])

MAX_MB = 5
MOST = 6  # for each garment
UPLOAD = {"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["photo"],
    "properties": {"photo": {"type": "string", "format": "binary"}}}}}}}


def with_link(tailor: Tailor, row: dict) -> Photo:
    return Photo(**row, url=photo_files.links(tailor, [row["path"]]).get(row["path"]))


def add(tailor: Tailor, item_id: uuid.UUID, photo_id: uuid.UUID, type: PhotoType, content: bytes) -> Photo:
    items = (
        tailor.db.table("order_items").select("order_id,photos(id,type,path)")
        .eq("id", str(item_id)).execute().data
    )
    if not items:
        raise AppError(404, "item_not_found", "This garment was not found.")
    saved = items[0]["photos"]
    for row in saved:
        if row["id"] == str(photo_id):
            return with_link(tailor, row)  # sent again, because the first answer was lost
    if len(saved) >= MOST:
        raise AppError(409, "too_many_photos", "This garment has the most photos it can have.")

    path = photo_files.new_path(tailor, items[0]["order_id"], photo_id)
    photo_files.store(tailor, path, clean_photo(content))
    row = {"id": str(photo_id), "type": type, "path": path}
    try:
        tailor.db.table("photos").insert({**row, "item_id": str(item_id)}).execute()
    except APIError:
        # The same photo may have arrived twice at once. Then the other one is saved, with this file.
        if not tailor.db.table("photos").select("id").eq("path", path).execute().data:
            photo_files.remove(tailor, [path])
            raise
    return with_link(tailor, row)


@router.post("/items/{item_id}/photos", openapi_extra=UPLOAD)
async def add_photo(
    item_id: uuid.UUID, id: uuid.UUID, request: Request, tailor: CurrentTailor, type: PhotoType = "design"
) -> Photo:
    """id is made by the page, once for each photo, so that sending it again never adds it twice."""
    content = await read_file(request, "photo", MAX_MB)
    return await run_in_threadpool(add, tailor, item_id, id, type, content)


@router.delete("/photos/{photo_id}", status_code=204)
def delete_photo(photo_id: uuid.UUID, tailor: CurrentTailor) -> Response:
    rows = tailor.db.table("photos").delete().eq("id", str(photo_id)).execute().data
    if not rows:
        raise not_found()
    photo_files.remove(tailor, [rows[0]["path"]])
    return Response(status_code=204)
