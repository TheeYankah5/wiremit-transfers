"""What the API accepts and returns. Names are camelCase outside and snake_case inside."""
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import Path
from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field
from pydantic.alias_generators import to_camel

from wiremit_common.fees import MAXIMUM_AMOUNT, MINIMUM_AMOUNT

Status = Literal["PENDING", "PAID", "FAILED", "CANCELLED"]

# PostgreSQL's BIGINT stops here; without the limit a huge id would be a database error instead of a clear 400.
BIGINT_MAX = 2**63 - 1
PathId = Annotated[int, Path(ge=1, le=BIGINT_MAX)]
BodyId = Annotated[int, Field(strict=True, ge=1, le=BIGINT_MAX)]    # strict: true and "1" are not ids


def _not_a_boolean(value):
    if isinstance(value, bool):
        raise ValueError("must be a number")
    return value


def _check_amount(amount: Decimal) -> Decimal:
    if not MINIMUM_AMOUNT <= amount <= MAXIMUM_AMOUNT:
        raise ValueError("must be between 10 and 1,000 USD")
    if amount != round(amount, 2):
        raise ValueError("must have at most 2 decimal places")
    return round(amount, 2)


Amount = Annotated[Decimal, BeforeValidator(_not_a_boolean), AfterValidator(_check_amount)]


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TransferIn(ApiModel):
    # Refuse unknown fields, so nobody believes they can set the fee or the status.
    model_config = ConfigDict(extra="forbid")

    customer_id: BodyId
    recipient_id: BodyId
    amount: Amount = Field(examples=[100])


class TransferOut(ApiModel):
    id: int
    customer_id: int
    recipient_id: int
    # Decimals leave as strings ("3.00"): a JSON number is a float in most clients, and floats lose cents.
    amount: Decimal
    fee: Decimal
    total: Decimal
    status: Status
    created_at: datetime


class QuoteOut(ApiModel):
    amount: Decimal
    fee: Decimal
    total: Decimal


class PersonOut(ApiModel):
    id: int
    full_name: str
