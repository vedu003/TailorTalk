"""Practice mode: example answers, for tests and for trying the screens without any keys.

The first answer is the example order from the requirements, where everything is clear. The next
one has every kind of doubt. Then they take turns.
"""

import itertools
from datetime import timedelta

from app.voice.base import VoiceContext, VoiceResult
from app.voice.extracted import (
    ExtractedFabric,
    ExtractedItem,
    ExtractedMeasurement,
    ExtractedOrder,
)

EXAMPLE = (
    "Ramesh, deliver Friday. Shirt, blue cotton two and a half metres from shop, chest 40, "
    "length 29, sleeve 24. Pant, grey terry wool, his own cloth, waist 34, length 40."
)
DOUBTFUL = (
    "Suresh, phone 98000 05678, deliver after the festival. Two shirts, white linen, chest 102, "
    "length 29, no, 30, sleeve 2 feet, shoulder 18, neck 15 and a half, two pockets. Pant, waist 34, "
    "bottom 90, hip. Kurta, length 42, side cut 9. Make the collar like last time."
)


def size(key, value, heard, unit=None, others=(), label=None, clear=True):
    return ExtractedMeasurement(name_was_clear=clear, key=key, label=label or key, value=value, unit=unit, extra_inches=None,
                                other_values=list(others), source_text=heard)


def item(garment, name, sizes, fabric=None, quantity=None, note=None):
    return ExtractedItem(garment=garment, garment_name=name, size_group=None, quantity=quantity,
                         fabric=fabric, measurements=sizes, design_note=note)


def fabric(kind, colour, heard, length=None, source=None):
    return ExtractedFabric(type=kind, colour=colour, length=length, length_unit="m" if length else None,
                           price=None, source=source, source_text=heard)


def example_order(context: VoiceContext) -> ExtractedOrder:
    to_friday = (4 - context.today.weekday()) % 7 or 7  # the next Friday after today
    return ExtractedOrder(
        customer_name="Ramesh", name_latin="ramesh", customer_phone=None,
        delivery_date=context.today + timedelta(days=to_friday), delivery_words="deliver Friday",
        items=[
            item("shirt", "Shirt",
                 [size("chest", 40, "chest 40"), size("length", 29, "length 29"),
                  size("sleeve", 24, "sleeve 24")],
                 fabric("cotton", "blue", "blue cotton two and a half metres from shop", "2.5", "shop")),
            item("pant", "Pant", [size("waist", 34, "waist 34"), size("length", 40, "length 40")],
                 fabric("terry wool", "grey", "grey terry wool, his own cloth", source="customer")),
        ],
        unplaced=[],
    )


def doubtful_order(context: VoiceContext) -> ExtractedOrder:
    """Two of these values are wrong on purpose, as a real reader may be: shoulder and pant length."""
    return ExtractedOrder(
        customer_name="Suresh", name_latin="suresh", customer_phone="98000 05678",
        delivery_date=None, delivery_words="deliver after the festival",
        items=[
            item("shirt", "shirts",
                 [size("chest", 102, "chest 102"), size("length", 30, "length 29, no, 30", others=[29]),
                  size("sleeve", 2, "sleeve 2 feet", "ft"), size("shoulder", 13, "shoulder 18"),
                  size("neck", "15.5", "neck 15 and a half")],
                 fabric("linen", "white", "white linen"), quantity=2, note="two pockets"),
            item("pant", "Pant", [size("waist", 34, "waist 34"), size("length", 41, "pant length 41"),
                                  size("bottom", 90, "bottom 90")]),
            item("other", "Kurta", [size("length", 42, "length 42"),
                                    size("custom", 9, "side cut 9", label="side cut")]),
        ],
        unplaced=["Make the collar like last time"],
    )


class FakePipeline:
    def __init__(self):
        self._turns = itertools.cycle([(EXAMPLE, example_order), (DOUBTFUL, doubtful_order)])

    def start(self) -> None:
        pass  # nothing to load

    def process(self, audio: bytes, mime_type: str, context: VoiceContext) -> VoiceResult:
        words, order = next(self._turns)
        return VoiceResult(transcript=words, detected_language="en", order=order(context), practice=True)

    def fill(self, transcript: str, context: VoiceContext) -> VoiceResult:
        return VoiceResult(transcript=transcript, practice=True)
