"""Turns what was understood into a draft for the check screen: adds the usual unit where none was
spoken, and marks everything that looks doubtful. The same for every way of reading voice.

Nothing is dropped silently. Whatever does not fit the form goes to "unplaced", with its words.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.database.models import (
    DraftCustomer,
    DraftDelivery,
    DraftFabric,
    DraftItem,
    DraftSize,
    VoiceDraft,
)
from app.helpers.checks import (
    Flag,
    SizeGroup,
    Unit,
    check_delivery,
    check_heard,
    check_size,
    feet_to_inches,
    missing_sizes,
)
from app.helpers.garments import CUSTOM, OTHER, allowed_measurements, garments
from app.voice.base import VoiceResult
from app.voice.extracted import (
    ExtractedFabric,
    ExtractedItem,
    ExtractedMeasurement,
    ExtractedOrder,
)
from app.voice.leftovers import unused_numbers

LARGEST = Decimal("9999.99")
LARGEST_PRICE = Decimal("99999999.99")


def two_decimals(value: Decimal) -> Decimal:
    """15 3/8 is 15.375, and is kept as 15.38."""
    return value.quantize(Decimal("0.01"), ROUND_HALF_UP)


class DraftMaker:
    def __init__(self, transcript: str, default_unit: Unit):
        self.transcript = transcript
        self.default_unit = default_unit
        self.unplaced: list[str] = []

    def put_aside(self, *words: str | None) -> None:
        """The first words that say anything are shown under "Heard but not placed"."""
        text = next((word.strip() for word in words if word and word.strip()), None)
        if text and text not in self.unplaced:
            self.unplaced.append(text)

    def text(self, value: str | None, longest: int = 100) -> str:
        value = (value or "").strip()
        if len(value) <= longest:
            return value
        self.put_aside(value)
        return ""

    def size(self, spoken: ExtractedMeasurement, garment: str, group: SizeGroup) -> DraftSize | None:
        if spoken.value is None:
            self.put_aside(spoken.source_text, spoken.label)
            return None
        in_feet = spoken.unit == "ft"
        value = feet_to_inches(spoken.value, spoken.extra_inches) if in_feet else spoken.value
        if not 0 < value <= LARGEST or two_decimals(value) == 0:
            self.put_aside(spoken.source_text, f"{spoken.label} {spoken.value}")
            return None
        if spoken.extra_inches and not in_feet:
            self.put_aside(spoken.source_text)  # a second number that has no place

        value = two_decimals(value)
        unit = "in" if in_feet else spoken.unit or self.default_unit
        key, label = spoken.key, ""
        if key not in allowed_measurements(garment):
            key, label = CUSTOM, self.text(spoken.label or spoken.key.replace(CUSTOM, ""))
        flags = check_size(garments().get(garment), key, group, value, unit)
        if in_feet:
            flags.append(Flag(code="converted_from_feet"))
        flags += check_heard(spoken.source_text, self.transcript, spoken.value, spoken.other_values)
        if not spoken.name_was_clear:
            flags.append(Flag(code="name_unclear"))
        return DraftSize(key=key, label=label, value=value, unit=unit,
                         unit_was_spoken=spoken.unit is not None, heard=spoken.source_text.strip(),
                         other_values=spoken.other_values, flags=flags)

    def fabric(self, spoken: ExtractedFabric | None) -> DraftFabric | None:
        if spoken is None:
            return None
        numbers = {"length": (spoken.length, Decimal("0.005"), LARGEST),
                   "price": (spoken.price, Decimal(0), LARGEST_PRICE)}
        kept = {}
        for name, (number, low, high) in numbers.items():
            fits = number is not None and low <= number <= high
            kept[name] = two_decimals(number) if fits else None
            if number is not None and not fits:
                self.put_aside(spoken.source_text, str(number))
        return DraftFabric(type=self.text(spoken.type), colour=self.text(spoken.colour),
                           length_unit=spoken.length_unit or "m", source=spoken.source,
                           heard=spoken.source_text.strip(), **kept)

    def item(self, spoken: ExtractedItem) -> DraftItem:
        garment = spoken.garment if spoken.garment in garments() else OTHER
        name = ""
        if garment == OTHER:
            name = self.text(spoken.garment_name or spoken.garment.replace(OTHER, ""))
        quantity = 1 if spoken.quantity is None else spoken.quantity
        if not 1 <= quantity <= 100:
            self.put_aside(f"{spoken.garment_name or spoken.garment} × {quantity}")
            quantity = 1

        group = spoken.size_group or "adult"
        sizes = [self.size(one, garment, group) for one in last_of_each(spoken.measurements)]
        sizes = [size for size in sizes if size is not None]
        return DraftItem(garment=garment, garment_name=name, size_group=group, quantity=quantity,
                         fabric=self.fabric(spoken.fabric), measurements=sizes,
                         missing=missing_sizes(garments().get(garment), [size.key for size in sizes]),
                         design_note=self.text(spoken.design_note, 2000))


def last_of_each(spoken: list[ExtractedMeasurement]) -> list[ExtractedMeasurement]:
    """When one size came twice, keeps the last. The earlier numbers stay visible beside it."""
    kept: dict[str, ExtractedMeasurement] = {}
    for one in spoken:
        name = one.key if one.key != CUSTOM else f"{CUSTOM} {one.label.strip().casefold()}"
        if earlier := kept.pop(name, None):
            if one.value is None:
                one, earlier = earlier, one  # a name without a number never replaces a number
            others = [*earlier.other_values, earlier.value, *one.other_values]
            one = one.model_copy(update={"other_values": [n for n in others if n is not None]})
        kept[name] = one
    return list(kept.values())


def used_words(order: ExtractedOrder, unplaced: list[str]) -> list[str]:
    """Every piece of the transcript that the tailor will see in the form, or beside it."""
    used = [order.customer_phone, order.delivery_words, *unplaced]
    for item in order.items:
        used += [one.source_text for one in item.measurements]
        used += [item.fabric and item.fabric.source_text, item.design_note]
        if item.quantity:
            used.append(str(item.quantity))
    return [words for words in used if words]


def make_draft(result: VoiceResult, default_unit: Unit, today: date) -> VoiceDraft:
    transcript = result.transcript.strip()
    draft = VoiceDraft(status="no_speech", transcript=transcript, order_date=today,
                       detected_language=result.detected_language, practice=result.practice,
                       error_code=result.error_code)
    if not transcript:
        return draft
    order = result.order
    if order is None:
        draft.status = "transcript_only"
        return draft

    maker = DraftMaker(transcript, default_unit)
    draft.status = "ok"
    draft.customer = DraftCustomer(
        name=maker.text(order.customer_name), name_latin=maker.text(order.name_latin),
        phone=maker.text(order.customer_phone, 30),
    )
    words = (order.delivery_words or "").strip()
    flags = check_delivery(order.delivery_date, today)
    if words and order.delivery_date is None:
        flags = [Flag(code="check_date")]
    draft.delivery_date = DraftDelivery(value=order.delivery_date, heard=words, flags=flags)
    draft.items = [maker.item(item) for item in order.items]
    for words in order.unplaced:
        maker.put_aside(words)
    for words in unused_numbers(transcript, used_words(order, maker.unplaced), order.customer_phone or ""):
        maker.put_aside(words)
    draft.unplaced = maker.unplaced
    return draft
