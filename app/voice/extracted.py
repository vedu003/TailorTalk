"""What was understood from the spoken words, before any check. Gemini will fill this in (step 4).

The descriptions are part of the instructions that Gemini reads.
"""

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class ExtractedMeasurement(BaseModel):
    key: str = Field(description="A key from the garment's list, or 'custom'")
    label: str = Field(description="The measurement name as spoken")
    value: Decimal
    unit: Literal["in", "cm", "ft"] | None = Field(description="Only if spoken, else null")
    extra_inches: Decimal | None = Field(description="For '3 feet 2 inches': value 3, extra_inches 2")
    other_values: list[Decimal] = Field(description="Earlier numbers the tailor corrected")
    source_text: str = Field(description="Exact words from the transcript")


class ExtractedFabric(BaseModel):
    type: str | None
    colour: str | None
    length: Decimal | None
    length_unit: Literal["m", "yd"] | None
    price: Decimal | None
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
