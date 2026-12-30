"""What was understood from the spoken words, before any check. Gemini fills this in.

The descriptions are part of the instructions that Gemini reads.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, WithJsonSchema

Number = Annotated[Decimal, WithJsonSchema({"type": "number"})]
# Gemini sometimes writes an empty text for "no number". That must not spoil the rest of the order.
MaybeNumber = Annotated[Number | None, BeforeValidator(lambda value: None if value == "" else value)]


class ExtractedMeasurement(BaseModel):
    key: str = Field(description="A key from the garment's list, or 'custom'")
    label: str = Field(description="The measurement name as spoken")
    name_was_clear: bool = Field(description="False if the measurement's name is misspelt or garbled in "
                                             "the transcript, and you worked out what it must be")
    value: MaybeNumber = Field(description="Null if no number was spoken")
    unit: Literal["in", "cm", "ft"] | None = Field(description="Only if spoken, else null")
    extra_inches: MaybeNumber = Field(description="For '3 feet 2 inches': value 3, extra_inches 2")
    other_values: list[Number] = Field(description="Earlier numbers the tailor corrected")
    source_text: str = Field(description="Exact words from the transcript")


class ExtractedFabric(BaseModel):
    type: str | None
    colour: str | None
    length: MaybeNumber
    length_unit: Literal["m", "yd"] | None
    price: MaybeNumber
    source: Literal["shop", "customer"] | None
    source_text: str


class ExtractedItem(BaseModel):
    garment: str = Field(description="A garment key from the list, or 'other'")
    garment_name: str = Field(description="The garment name as spoken")
    size_group: Literal["adult", "child"] | None
    quantity: int | None
    fabric: ExtractedFabric | None
    measurements: list[ExtractedMeasurement]
    design_note: str | None


class ExtractedOrder(BaseModel):
    customer_name: str | None
    name_latin: str | None
    customer_phone: str | None
    delivery_date: date | None
    delivery_words: str | None
    items: list[ExtractedItem]
    unplaced: list[str] = Field(description="Order-like words that could not be placed safely")


class HeardOrder(BaseModel):
    """When Gemini listens to the recording itself."""
    transcript: str = Field(description="Every word that was spoken, exactly. Empty if nobody spoke")
    language: str | None = Field(description="Two-letter code of the main language, such as hi")
    order: ExtractedOrder

    def language_code(self) -> str | None:
        """The page can show only a real code."""
        code = (self.language or "").strip().lower()
        return code if re.fullmatch("[a-z]{2,3}", code) else None
