"""Finds sizes and dates that look wrong. Pure functions: no network and no database.

These functions only report. They never change a value or a unit: only the tailor does that.
"""

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.helpers.garments import Garment

CM_PER_INCH = Decimal("2.54")
INCHES_PER_FOOT = 12

Unit = Literal["in", "cm"]
SizeGroup = Literal["adult", "child"]


class Flag(BaseModel):
    code: Literal["out_of_range", "unit_mismatch", "check_date"]
    suggested_unit: Unit | None = None
    # The usual lowest and highest size, in the unit of the value, to show to the tailor.
    usual: tuple[Decimal, Decimal] | None = None


def range_in(unit: Unit, inches: tuple[Decimal, Decimal]) -> tuple[Decimal, Decimal]:
    factor = CM_PER_INCH if unit == "cm" else Decimal(1)
    return inches[0] * factor, inches[1] * factor


def check_size(
    garment: Garment | None, key: str, size_group: SizeGroup, value: Decimal, unit: Unit
) -> list[Flag]:
    """garment is None when it is not in our list. Then, as for a custom size, no range is known."""
    if garment is None or key not in garment.measurements:
        return []
    inches = getattr(garment.measurements[key], size_group)
    low, high = range_in(unit, inches)
    if low <= value <= high:
        return []
    other_unit: Unit = "in" if unit == "cm" else "cm"
    other_low, other_high = range_in(other_unit, inches)
    if other_low <= value <= other_high:
        return [Flag(code="unit_mismatch", suggested_unit=other_unit, usual=(low, high))]
    return [Flag(code="out_of_range", usual=(low, high))]


def missing_sizes(garment: Garment | None, present: Iterable[str]) -> list[str]:
    present = set(present)
    return [key for key in garment.required if key not in present] if garment else []


def check_delivery(delivery: date | None, today: date) -> list[Flag]:
    if delivery is None or today <= delivery <= today + timedelta(days=365):
        return []
    return [Flag(code="check_date")]


def feet_to_inches(feet: Decimal, extra_inches: Decimal | None = None) -> Decimal:
    """"3 feet 2 inches" is 38. Whoever uses this must ask the tailor to confirm the result."""
    return feet * INCHES_PER_FOOT + (extra_inches or 0)
