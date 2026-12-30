"""The shapes of the data that the page sends and receives."""

import uuid
from datetime import date
from decimal import Decimal
from functools import cache
from typing import Annotated, Literal
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    SecretStr,
    StringConstraints,
    model_validator,
)

from app.helpers.checks import Flag, SizeGroup, Unit
from app.helpers.garments import CUSTOM, OTHER, allowed_measurements, garments
from app.helpers.names import clean_phone, to_latin

Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
# 72 is the longest password that Supabase can use.
NewPassword = Annotated[SecretStr, Field(min_length=8, max_length=72)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SignUp(Input):
    email: Email
    password: NewPassword


class LogIn(Input):
    email: Email
    password: Annotated[SecretStr, Field(min_length=1, max_length=72)]


class ForgotPassword(Input):
    email: Email


class ResetPassword(Input):
    access_token: SecretStr  # comes from the link in the reset email
    password: NewPassword


class AuthStatus(BaseModel):
    status: Literal["logged_in", "logged_out", "confirm_email", "email_sent", "password_changed"]


@cache
def known_timezones() -> set[str]:
    return available_timezones()


def check_timezone(value: str) -> str:
    if value not in known_timezones():
        raise ValueError("unknown timezone")
    return value


def text(minimum: int, maximum: int):
    return StringConstraints(strip_whitespace=True, min_length=minimum, max_length=maximum)


# Languages are checked only for their form, so adding one needs no change here.
LanguageCode = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}$")]


class Profile(Input):
    name: Annotated[str, text(1, 100)]
    shop_name: Annotated[str, text(0, 100)] = ""
    default_unit: Literal["in", "cm"] = "in"
    ui_language: LanguageCode = "en"
    speech_language: LanguageCode | Literal["auto"] = "auto"
    timezone: Annotated[str, AfterValidator(check_timezone)] = "Asia/Kolkata"


class SavedProfile(Profile):
    id: uuid.UUID  # lets the page keep an unfinished order for this tailor only


class CheckInput(BaseModel):
    """The page may send its whole form. Parts that need no check are ignored."""
    model_config = ConfigDict(extra="ignore")


class SizeToCheck(CheckInput):
    key: str
    label: Annotated[str, text(0, 100)] = ""
    # More than two decimals is an error, because rounding here would silently change a size.
    value: Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2)]
    unit: Unit  # always needed: a size without a unit is never guessed

    @model_validator(mode="after")
    def custom_has_a_name(self):
        if self.key == CUSTOM and not self.label:
            raise ValueError("a custom size needs a name")
        return self


class ItemToCheck(CheckInput):
    garment: str
    garment_name: Annotated[str, text(0, 100)] = ""
    size_group: SizeGroup = "adult"
    measurements: Annotated[list[SizeToCheck], Field(max_length=60)] = []

    @model_validator(mode="after")
    def names_are_known(self):
        if self.garment != OTHER and self.garment not in garments():
            raise ValueError("unknown garment")
        if self.garment == OTHER and not self.garment_name:
            raise ValueError("a garment outside the list needs a name")
        keys = [size.key for size in self.measurements if size.key != CUSTOM]
        if not set(keys) <= allowed_measurements(self.garment):
            raise ValueError("unknown measurement for this garment")
        if len(keys) != len(set(keys)):
            raise ValueError("the same measurement twice")
        return self


class DeliveryToCheck(CheckInput):
    value: date | None = None


class CustomerToCheck(CheckInput):
    name: Annotated[str, text(0, 100)] | None = None


class OrderToCheck(CheckInput):
    customer_id: uuid.UUID | None = None
    customer: CustomerToCheck | None = None
    delivery_date: DeliveryToCheck = DeliveryToCheck()
    items: Annotated[list[ItemToCheck], Field(max_length=50)] = []


class Checked(BaseModel):
    flags: list[Flag]


class CheckedItem(BaseModel):
    missing: list[str]
    measurements: list[Checked]


class CheckedOrder(BaseModel):
    """Items and measurements are in the same order as they were sent."""
    missing: list[Literal["customer_name", "garment"]]
    delivery_date: Checked
    items: list[CheckedItem]


# Customers


def empty_to_none(value):
    return None if isinstance(value, str) and not value.strip() else value


Phone = Annotated[
    Annotated[str, AfterValidator(clean_phone)] | None, BeforeValidator(empty_to_none)
]


class CustomerInput(Input):
    name: Annotated[str, text(1, 100)]
    # English letters, only for search. Made from the name when the tailor leaves it empty.
    name_latin: Annotated[str, text(0, 100)] = ""
    phone: Phone = None

    @model_validator(mode="after")
    def fill_name_latin(self):
        self.name_latin = to_latin(self.name_latin or self.name)
        return self


class Customer(BaseModel):
    id: uuid.UUID
    name: str
    name_latin: str
    phone: str | None


class FoundCustomer(Customer):
    last_order_date: date | None  # helps to tell two people with the same name apart


# Saving orders. These accept nothing unknown and nothing left out, because an edit replaces what
# was saved: a forgotten part must be an error, and must never wipe sizes.


class FabricToSave(Input):
    type: Annotated[str, text(0, 100)] = ""
    colour: Annotated[str, text(0, 100)] = ""
    length: Annotated[Decimal, Field(gt=0, max_digits=6, decimal_places=2)] | None = None
    length_unit: Literal["m", "yd"] = "m"
    price: Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)] | None = None
    source: Literal["shop", "customer"] | None = None


class SizeToSave(SizeToCheck):
    model_config = ConfigDict(extra="forbid")
    confirmed: bool = False  # the tailor tapped "It's correct"


class ItemToSave(ItemToCheck):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID | None = None  # only for a garment that is already saved
    quantity: Annotated[int, Field(ge=1, le=100)] = 1
    design_note: Annotated[str, text(0, 2000)] = ""
    fabric: FabricToSave | None
    measurements: Annotated[list[SizeToSave], Field(max_length=60)]


class DeliveryToSave(DeliveryToCheck):
    model_config = ConfigDict(extra="forbid")
    confirmed: bool = False


class OrderEdit(OrderToCheck):
    model_config = ConfigDict(extra="forbid")
    customer_id: uuid.UUID
    customer: None = None
    order_date: date
    delivery_date: DeliveryToSave
    items: Annotated[list[ItemToSave], Field(min_length=1, max_length=50)]


class NewOrder(OrderEdit):
    client_request_id: uuid.UUID  # made once when the form opens, so a double tap saves once
    customer_id: uuid.UUID | None = None
    customer: CustomerInput | None = None

    @model_validator(mode="after")
    def one_customer(self):
        if (self.customer_id is None) == (self.customer is None):
            raise ValueError("send either customer_id or customer")
        if any(item.id for item in self.items):
            raise ValueError("a new order cannot hold saved garments")
        return self


class SavedOrder(BaseModel):
    id: uuid.UUID


# Voice


class VoiceLimits(BaseModel):
    max_seconds: int


# Reading orders


def plain_number(value: Decimal) -> str:
    """40.00 is shown as 40, and 15.50 as 15.5."""
    text = f"{value:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


PlainDecimal = Annotated[Decimal, PlainSerializer(plain_number, return_type=str)]
Status = Literal["pending", "ready", "delivered", "cancelled"]


class StatusChange(Input):
    status: Status


class GarmentSummary(BaseModel):
    garment: str
    garment_name: str
    quantity: int


class OrderSummary(BaseModel):
    id: uuid.UUID
    order_date: date
    delivery_date: date | None
    status: Status
    garments: list[GarmentSummary]


class ListedOrder(OrderSummary):
    customer: Customer


class CustomerWithOrders(Customer):
    orders: list[OrderSummary]  # newest first


class Fabric(BaseModel):
    type: str
    colour: str
    length: PlainDecimal | None
    length_unit: Literal["m", "yd"]
    price: PlainDecimal | None
    source: Literal["shop", "customer"] | None


class Size(BaseModel):
    key: str
    label: str
    value: PlainDecimal
    unit: Unit


def only_one(value):
    """The database may give a garment's single fabric as a list of one, or of none."""
    if isinstance(value, list):
        return value[0] if value else None
    return value


PhotoType = Literal["design", "fabric", "reference"]


class Photo(BaseModel):
    id: uuid.UUID
    type: PhotoType
    url: str | None  # works for an hour. None when storage could not be reached


class Item(GarmentSummary):
    id: uuid.UUID
    size_group: SizeGroup
    design_note: str
    fabric: Annotated[Fabric | None, BeforeValidator(only_one)]
    measurements: list[Size]
    photos: list[Photo]


class Order(BaseModel):
    id: uuid.UUID
    customer: Customer
    order_date: date
    delivery_date: date | None
    status: Status
    items: list[Item]


# The draft of a spoken order, for the check screen. Nothing of it is saved.


class DraftCustomer(BaseModel):
    name: str = ""
    name_latin: str = ""
    phone: str = ""


class DraftDelivery(BaseModel):
    value: date | None = None
    heard: str = ""
    flags: list[Flag] = []


class DraftFabric(Fabric):
    heard: str


class DraftSize(Size):
    unit_was_spoken: bool
    heard: str  # the exact words this value came from
    other_values: list[PlainDecimal]
    flags: list[Flag]


class DraftItem(GarmentSummary):
    size_group: SizeGroup
    fabric: DraftFabric | None
    measurements: list[DraftSize]
    missing: list[str]
    design_note: str


class VoiceWords(BaseModel):
    transcript: str = Field(min_length=1, max_length=20_000)


class VoiceDraft(BaseModel):
    status: Literal["ok", "transcript_only", "no_speech"]
    transcript: str
    detected_language: str | None
    practice: bool  # these are example words, not what the tailor said
    error_code: str | None = None  # why the form could not be filled, when trying again may help
    customer: DraftCustomer = DraftCustomer()
    order_date: date
    delivery_date: DraftDelivery = DraftDelivery()
    items: list[DraftItem] = []
    unplaced: list[str] = []  # heard, but it did not fit anywhere
