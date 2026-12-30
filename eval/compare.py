"""Compares a filled draft with what was really said. No internet here, so that it can be tested."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.database.models import DraftItem, VoiceDraft


@dataclass
class Score:
    """What became of the spoken sizes. "unflagged" is the dangerous one: a wrong number that nobody
    is asked about."""
    correct: int = 0
    empty: list[str] = field(default_factory=list)
    flagged: list[str] = field(default_factory=list)
    unflagged: list[str] = field(default_factory=list)

    @property
    def spoken(self) -> int:
        return self.correct + len(self.empty) + len(self.flagged) + len(self.unflagged)

    def add(self, other: "Score") -> None:
        self.correct += other.correct
        for name in ("empty", "flagged", "unflagged"):
            getattr(self, name).extend(getattr(other, name))


def read_size(text: str | int | float, unit: str) -> tuple[Decimal, str]:
    """40 or "102 cm". Without a unit, it is the tailor's usual one."""
    number, _, spoken_unit = str(text).partition(" ")
    return Decimal(number), spoken_unit or unit


def sizes_of(item: DraftItem) -> dict:
    return {(size.label or size.key).casefold(): size for size in item.measurements}


def name_of(item: DraftItem) -> str:
    return (item.garment_name or item.garment).casefold()


def pair_up(expected: list[dict], items: list[DraftItem]) -> list[tuple[dict | None, DraftItem | None]]:
    """Each expected garment with the first unused one of the same name, then what is left over."""
    left = list(items)
    pairs = []
    for want in expected:
        found = next((item for item in left if name_of(item) == want["garment"].casefold()), None)
        if found:
            left.remove(found)
        pairs.append((want, found))
    return pairs + [(None, item) for item in left]


def score_sizes(expected: list[dict], draft: VoiceDraft, unit: str) -> Score:
    score = Score()
    for want, item in pair_up(expected, draft.items):
        garment = want["garment"] if want else name_of(item)
        wanted = {key.casefold(): read_size(size, unit) for key, size in (want or {}).get("sizes", {}).items()}
        found = sizes_of(item) if item else {}
        for key, (value, its_unit) in wanted.items():
            if key not in found:
                score.empty.append(f"{garment} {key} {value}")
        for key, size in found.items():
            if key in wanted and (size.value, size.unit) == wanted[key]:
                score.correct += 1
                continue
            said = "{} {}".format(*wanted[key]) if key in wanted else "nothing"
            text = f"{garment} {key}: said {said}, got {size.value.normalize():f} {size.unit}"
            (score.flagged if size.flags else score.unflagged).append(text)
    return score


def flags_of(draft: VoiceDraft) -> dict[str, list[str]]:
    return {f"{name_of(item)} {key}": [flag.code for flag in size.flags]
            for item in draft.items for key, size in sizes_of(item).items() if size.flags}


def mistakes(case: dict, draft: VoiceDraft, unit: str) -> list[str]:
    """Everything that differs from a text example, in plain words."""
    score = score_sizes(case["items"], draft, unit)
    wrong = [f"not filled: {one}" for one in score.empty] + score.flagged + score.unflagged
    if len(case["items"]) != len(draft.items):
        wrong.append(f"garments: expected {len(case['items'])}, got {len(draft.items)}")
    if flags_of(draft) != case.get("flags", {}):
        wrong.append(f"warnings: expected {case.get('flags', {})}, got {flags_of(draft)}")
    if "customer" in case and draft.customer.name != case["customer"]:
        wrong.append(f"customer: expected {case['customer']}, got {draft.customer.name or 'nothing'}")
    if "delivery" in case and str(draft.delivery_date.value) != case["delivery"]:
        wrong.append(f"delivery: expected {case['delivery']}, got {draft.delivery_date.value}")
    for want, item in pair_up(case["items"], draft.items):
        for key, value in (want or {}).get("fabric", {}).items():
            got = getattr(item.fabric, key, None) if item else None
            same = Decimal(value) == got if key == "length" and got is not None else value == got
            if not same:
                wrong.append(f"{want['garment']} fabric {key}: expected {value}, got {got or 'nothing'}")
    beside = " ".join(draft.unplaced).casefold()
    for words in case.get("shown_beside", []):
        if not re.search(rf"(?<!\d){re.escape(words.casefold())}(?!\d)", beside):
            wrong.append(f"not shown to the tailor: {words}")
    return wrong
