"""Cleaning photos, and what is refused. No internet or database needed."""

import io
import uuid

import pytest
from PIL import Image

from app.helpers.errors import AppError
from app.helpers.photos import clean_photo
from tests.test_auth import code


def picture(size=(300, 200), kind="JPEG", colour="red", mode="RGB", **options):
    file = io.BytesIO()
    Image.new(mode, size, colour).save(file, kind, **options)
    return file.getvalue()


def opened(content):
    return Image.open(io.BytesIO(content))


def test_the_place_and_phone_are_removed():
    exif = Image.Exif()
    exif[0x010F] = "SecretPhone"
    exif.get_ifd(0x8825)[1] = "N"  # the start of a place on the map
    dirty = picture(exif=exif, comment=b"secret note")
    assert b"SecretPhone" in dirty and b"secret note" in dirty
    clean = clean_photo(dirty)
    assert b"SecretPhone" not in clean and b"secret note" not in clean and b"Exif" not in clean
    assert not opened(clean).getexif()


def test_a_sideways_photo_is_turned():
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn me", as phones write when held upright
    assert opened(clean_photo(picture((300, 200), exif=exif))).size == (200, 300)


@pytest.mark.parametrize(("size", "expected"), [((3200, 1600), (1600, 800)), ((300, 200), (300, 200))])
def test_large_photos_shrink_and_small_ones_do_not_grow(size, expected):
    clean = opened(clean_photo(picture(size)))
    assert (clean.size, clean.format, clean.mode) == (expected, "JPEG", "RGB")


@pytest.mark.parametrize("kind", ["PNG", "WEBP"])
def test_other_kinds_become_jpeg_and_see_through_becomes_white(kind):
    clean = opened(clean_photo(picture(kind=kind, mode="RGBA", colour=(255, 0, 0, 0))))
    assert clean.format == "JPEG" and min(clean.getpixel((5, 5))) > 250


@pytest.mark.parametrize("content", [
    b"", b"not a photo", picture()[:200], picture(kind="GIF"), b"%!PS-Adobe-3.0 EPSF-3.0",
    picture((5001, 5000), "PNG", mode="1", colour=0),  # a tiny file that unpacks into a huge picture
], ids=["empty", "text", "cut off", "gif", "eps", "huge"])
def test_refused(content):
    with pytest.raises(AppError, match="bad_photo"):
        clean_photo(content)


def test_who_and_how_much(browser, new_browser):
    from tests.test_auth import sign_up
    address = f"/api/items/{uuid.uuid4()}/photos?id={uuid.uuid4()}"
    assert code(new_browser().post(address, files={"photo": picture()})) == "not_logged_in"
    sign_up(browser)
    assert code(browser.post(address, files={"photo": b"x" * (5 * 1024 * 1024 + 1)})) == "photo_too_large"
    assert code(browser.post(address, files={"other": picture()})) == "bad_photo"
    assert code(browser.post(address + "&type=secret", files={"photo": picture()})) == "invalid_fields"


def test_only_photos_may_come_from_supabase(browser):
    policy = browser.get("/").headers["Content-Security-Policy"]
    assert "img-src 'self' blob: http://supabase.test" in policy and policy.startswith("default-src 'self';")
