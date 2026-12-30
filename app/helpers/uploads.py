"""Receives one file from the page, without ever taking in more than is allowed."""

from fastapi import Request
from starlette.datastructures import UploadFile

from app.helpers.errors import AppError

FORM_EXTRA = 10_000  # bytes that a form adds around its file


async def read_file(request: Request, name: str, max_mb: int) -> bytes:
    """The file with this name, such as "audio" or "photo". Errors are named after it. FastAPI's own
    way would first take in a file of any size, even from a visitor who is not logged in."""
    too_large = AppError(413, f"{name}_too_large", "This file is too large.")
    max_bytes = max_mb * 1024 * 1024
    length = request.headers.get("Content-Length", "")
    if not length.isdecimal():
        raise AppError(411, f"bad_{name}", "The size of the file is not known.")
    if int(length) > max_bytes + FORM_EXTRA:
        raise too_large
    async with request.form(max_files=1, max_fields=1) as form:
        file = form.get(name)
        if not isinstance(file, UploadFile):
            raise AppError(422, f"bad_{name}", f"Send one file named {name}.")
        content = await file.read()
    if len(content) > max_bytes:
        raise too_large
    return content
