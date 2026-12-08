import asyncio

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..config import settings
from ..schemas import ApiModel, Currency
from .sends import CURRENCIES

router = APIRouter(prefix="/v1", tags=["General"])

_METHODS = {
    "WALLET": "Wiremit wallet",
    "CASH": "Cash from an agent",
    "ECOCASH": "EcoCash",
    "ONEMONEY": "OneMoney",
    "INNBUCKS": "InnBucks",
    "OMARI": "O'mari",
    "BANK": "Bank account",
}


class MethodOut(ApiModel):
    code: str
    label: str
    currencies: list[Currency]


class Options(ApiModel):
    sandbox: bool
    demo_password: str | None
    methods: list[MethodOut]


@router.get("/health", include_in_schema=False)
async def health(request: Request):
    try:
        async with asyncio.timeout(4), request.app.state.pool.connection() as connection:
            await connection.execute("SELECT 1")
    except (psycopg.Error, TimeoutError):
        return JSONResponse({"status": "error", "message": "The database cannot be reached"}, status_code=503)
    return {"status": "ok"}


@router.get("/options")
async def options() -> Options:
    """The ways to send and receive money, and whether this is the sandbox."""
    return Options(
        sandbox=settings.sandbox,
        demo_password=settings.demo_password if settings.sandbox else None,
        methods=[MethodOut(code=c, label=label, currencies=CURRENCIES[c]) for c, label in _METHODS.items()],
    )
