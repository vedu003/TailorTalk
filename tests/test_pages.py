"""The page files and the screen texts. tests/browser tests the screens themselves."""

import json
import re
from pathlib import Path

import pytest

from app.helpers.errors import AUTH_ERRORS
from app.helpers.garments import garments

I18N = Path("static/i18n")
LANGUAGES = json.loads((I18N / "languages.json").read_text(encoding="utf-8"))
SCRIPTS = "\n".join(p.read_text(encoding="utf-8") for p in Path("static/js").rglob("*.js"))


def texts(language):
    def no_repeats(pairs):
        keys = [key for key, _ in pairs]
        assert len(keys) == len(set(keys)), f"a key is there twice in {language}.json"
        return dict(pairs)
    return json.loads((I18N / f"{language}.json").read_text(encoding="utf-8"),
                      object_pairs_hook=no_repeats)


ENGLISH = texts("en")


def test_every_language_file_is_listed():
    assert {p.stem for p in I18N.glob("*.json")} - {"languages"} == set(LANGUAGES)


@pytest.mark.parametrize("language", LANGUAGES)
def test_every_language_has_every_text(language):
    translated = texts(language)
    assert translated.keys() == ENGLISH.keys()
    for key, text in translated.items():
        assert text.strip(), key
        assert set(re.findall(r"{\w+}", text)) == set(re.findall(r"{\w+}", ENGLISH[key])), key


def test_every_text_the_screens_ask_for_exists():
    group = "|".join({key.split(".")[0] for key in ENGLISH})
    used = set(re.findall(rf'"((?:{group})\.\w+)"', SCRIPTS))
    assert len(used) > 40
    assert used <= ENGLISH.keys()


def test_every_garment_and_server_error_has_a_text():
    code = "\n".join(p.read_text(encoding="utf-8") for p in Path("app").rglob("*.py"))
    errors = set(re.findall(r'AppError\(\s*\d+,\s*"(\w+)"', code)) | {e[1] for e in AUTH_ERRORS.values()}
    errors |= {f"{file}_too_large" for file in ("audio", "photo")}  # made in uploads.py
    only_for_developers = {"missing_header"}
    assert {f"error.{e}" for e in errors - only_for_developers} <= ENGLISH.keys()
    assert {f"garment.{key}" for key in garments()} <= ENGLISH.keys()


def test_text_from_people_is_never_used_as_html():
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write", SCRIPTS)


def test_page_files_are_served(browser):
    page = browser.get("/")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert "script-src" not in page.headers["Content-Security-Policy"]  # nothing beyond 'self'
    for link in re.findall(r'(?:href|src)="(/[^"]+)"', page.text):
        assert browser.get(link).headers["Cache-Control"] == "no-cache", link
    assert "javascript" in browser.get("/static/js/app.js").headers["content-type"]
    for private in ("/static/../.env", "/static/%2e%2e/.env", "/.env", "/static/nothing.js"):
        assert browser.get(private).status_code == 404
