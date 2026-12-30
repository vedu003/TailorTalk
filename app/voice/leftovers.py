"""Finds numbers that were heard but are not in the form. An AI can leave something out without
saying so, and a size that vanishes is easy to miss. Numbers spoken as words are not found."""

import re

from app.helpers.names import english_digits

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
# A part of a sentence. A dot or comma between digits, as in 15.5, does not end it.
CLAUSE = re.compile(r"(?:[^,.;:!?।॥۔،\n]|(?<=\d)[.,](?=\d))+")
LONG = 8  # words. Of a longer part, only the words around the number are shown
AROUND = 3


def used_places(transcript: str, used: list[str]) -> list[tuple[int, int]]:
    """Where the words that were used stand. The same words again mean the next place."""
    places, after = [], {}
    for text in used:
        words = text.casefold().split()
        if not words:
            continue
        pattern = re.compile(r"(?<!\d)" + r"\s+".join(map(re.escape, words)) + r"(?!\d)", re.IGNORECASE)
        found = pattern.search(transcript, after.get(pattern.pattern, 0))
        if found:
            places.append(found.span())
            after[pattern.pattern] = found.end()
    return places


def unused_numbers(transcript: str, used: list[str], phone: str) -> list[str]:
    """The words around each number of the transcript that is in none of the used texts."""
    text = english_digits(transcript)
    places = used_places(text, [english_digits(one) for one in used])
    phone_digits = re.sub(r"\D", "", english_digits(phone))
    left = []
    for clause in CLAUSE.finditer(text):
        for number in NUMBER.finditer(text, *clause.span()):
            digits = re.sub(r"\D", "", number[0])
            in_phone = len(digits) >= 3 and digits in phone_digits
            if in_phone or any(a <= number.start() and number.end() <= b for a, b in places):
                continue
            words = clause[0].strip()
            if len(words.split()) > LONG:
                before = text[clause.start():number.start()].split()[-AROUND:]
                behind = text[number.end():clause.end()].split()[:AROUND]
                words = " ".join([*before, number[0], *behind])
            if words not in left:
                left.append(words)
    return left
