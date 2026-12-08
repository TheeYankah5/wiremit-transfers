"""Types the endpoints share. Names are camelCase outside and snake_case inside."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import Path
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints
from pydantic.alias_generators import to_camel

from wiremit_common.fees import MAXIMUM_AMOUNT, MINIMUM_AMOUNT

from .names import normalise_phone

Currency = Literal["USD", "ZWG", "ZAR", "GBP"]
Source = Literal["ECOCASH", "ONEMONEY", "INNBUCKS", "OMARI", "BANK"]
Method = Literal["WALLET", "CASH", "ECOCASH", "ONEMONEY", "INNBUCKS", "OMARI", "BANK"]
IdKind = Literal["NATIONAL_ID", "PASSPORT", "DRIVERS_LICENCE"]

PathId = Annotated[int, Path(ge=1, le=2**63 - 1)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80), AfterValidator(lambda n: " ".join(n.split()))]
Phone = Annotated[str, AfterValidator(normalise_phone), Field(examples=["0770000001"])]
Password = Annotated[str, StringConstraints(min_length=8, max_length=100)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6,8}$")]
Account = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9 ]{4,34}$")]


def _not_a_boolean(value):
    if isinstance(value, bool):
        raise ValueError("must be a number")
    return value


def _two_places(amount: Decimal) -> Decimal:
    if amount != round(amount, 2):
        raise ValueError("must have at most 2 decimal places")
    return round(amount, 2)


def _sendable(amount: Decimal) -> Decimal:
    if not MINIMUM_AMOUNT <= amount <= MAXIMUM_AMOUNT:
        raise ValueError("must be between 10 and 1,000 USD")
    return amount


def _positive(amount: Decimal) -> Decimal:
    if not 0 < amount <= 1_000_000:
        raise ValueError("must be more than 0")
    return amount


Money = Annotated[Decimal, BeforeValidator(_not_a_boolean), AfterValidator(_positive), AfterValidator(_two_places)]
SendAmount = Annotated[Decimal, BeforeValidator(_not_a_boolean), AfterValidator(_sendable), AfterValidator(_two_places)]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Input(ApiModel):
    model_config = ConfigDict(extra="forbid")


Channel = Literal["SMS", "WHATSAPP"]


class IdDetails(ApiModel):
    """What somebody's ID says. Anything that could not be read is empty."""

    id_kind: IdKind = "NATIONAL_ID"
    id_number: str | None = None
    full_name: str | None = None
    date_of_birth: date | None = None
    place_of_birth: str | None = None
    village_of_origin: str | None = None
    date_of_issue: date | None = None


class Profile(ApiModel):
    """Everything we know about a customer."""

    full_name: str
    phone: str
    message_channel: Channel
    customer_since: datetime
    verified_at: datetime | None
    checked_how: Literal["SELFIE", "IN_PERSON"] | None
    checked_by: str | None = Field(description="The colleague who checked their ID, if a person did")
    details: IdDetails | None


class Person(ApiModel):
    """Whoever is signed in."""

    id: int
    role: Literal["CUSTOMER", "TELLER", "ADMIN"]
    customer_id: int | None
    full_name: str
    phone: str
    verified: bool
    frozen: bool


class SendOut(ApiModel):
    id: int
    recipient_name: str
    recipient_phone: str
    method: Method | None
    account: str | None
    amount: Decimal
    fee: Decimal
    total: Decimal
    receive_currency: Currency
    receive_amount: Decimal
    rate: Decimal
    status: Literal["PENDING", "PAID", "FAILED", "CANCELLED"]
    stage: str | None = Field(description="Where a PENDING transfer is waiting")
    note: str | None
    can_cancel: bool
    created_at: datetime
