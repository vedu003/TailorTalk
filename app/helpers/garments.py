"""Loads the garment and measurement lists from garments.json and checks them for mistakes."""

import json
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, RootModel, ValidationError, model_validator

GARMENTS_FILE = Path(__file__).with_name("garments.json")

OTHER = "other"    # a garment that is not in the list, kept with its spoken name
CUSTOM = "custom"  # a measurement that is not in the list, kept with its spoken name

Inches = Annotated[Decimal, Field(gt=0)]
Key = Annotated[str, Field(pattern=r"^[a-z][a-z_]*$")]


class Ranges(BaseModel):
    """Lowest and highest usual size, in inches."""
    model_config = ConfigDict(extra="forbid")
    adult: tuple[Inches, Inches]
    child: tuple[Inches, Inches]

    @model_validator(mode="after")
    def low_before_high(self):
        for name in ("adult", "child"):
            low, high = getattr(self, name)
            if low >= high:
                raise ValueError(f"{name}: the first number must be smaller than the second")
        return self


class Garment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    required: list[Key]
    measurements: dict[Key, Ranges]

    @model_validator(mode="after")
    def keys_make_sense(self):
        unknown = set(self.required) - set(self.measurements)
        if unknown:
            raise ValueError(f"required but not in measurements: {', '.join(sorted(unknown))}")
        if len(self.required) != len(set(self.required)):
            raise ValueError("the same measurement is required twice")
        if CUSTOM in self.measurements:
            raise ValueError(f"'{CUSTOM}' cannot be used as a measurement name")
        return self


class GarmentList(RootModel[dict[Key, Garment]]):
    @model_validator(mode="after")
    def names_make_sense(self):
        if not self.root:
            raise ValueError("the list is empty")
        if OTHER in self.root:
            raise ValueError(f"'{OTHER}' cannot be used as a garment name")
        return self


class GarmentsError(Exception):
    """garments.json has a mistake. The message says where."""


def no_repeats(pairs):
    """JSON quietly keeps only the last of two equal names. That could hide a wrong range."""
    names = [name for name, _ in pairs]
    repeated = {name for name in names if names.count(name) > 1}
    if repeated:
        raise ValueError(f"written twice: {', '.join(sorted(repeated))}")
    return dict(pairs)


def read_garments(path: Path = GARMENTS_FILE) -> dict[str, Garment]:
    try:
        content = json.loads(
            path.read_text(encoding="utf-8"), parse_float=Decimal, object_pairs_hook=no_repeats
        )
        return GarmentList.model_validate(content).root
    except ValidationError as error:
        problems = [
            f"  - {' > '.join(str(part) for part in p['loc']) or 'file'}: {p['msg']}"
            for p in error.errors()
        ]
    except (OSError, ValueError) as error:
        problems = [f"  - {error}"]
    raise GarmentsError("\n".join([f"TailorTalk cannot start. Please fix {path.name}:", *problems]))


@cache
def garments() -> dict[str, Garment]:
    return read_garments()


def allowed_measurements(garment: str) -> set[str]:
    """For a garment outside the list, any known measurement name may be used."""
    if garment == OTHER:
        return {key for known in garments().values() for key in known.measurements}
    return set(garments()[garment].measurements)
