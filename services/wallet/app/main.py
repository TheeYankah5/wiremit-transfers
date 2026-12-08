"""The Wiremit wallet: accounts, identity checks, sending money to anyone, currencies, virtual cards, and the staff's work."""

import asyncio
import logging
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI, Request
from psycopg.errors import CheckViolation, UniqueViolation

from wiremit_common.kit import errors
from wiremit_common.kit.database import create_pool
from wiremit_common.kit.middleware import RequestContext

from .config import settings
from .delivery import chase
from .providers import Providers
from .routers import agents, auth, cards, general, identity, money, sends, staff

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
for noisy in ("httpx2", "httpcore2", "httpx", "httpcore"):
    logging.getLogger(noisy).setLevel(logging.WARNING)  # their lines contain phone numbers


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = settings
    app.state.pool = create_pool(settings)
    app.state.redis = redis.from_url(settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
    app.state.providers = Providers()
    await app.state.pool.open()
    chasing = asyncio.create_task(chase(app.state.pool, app.state.providers))
    yield
    chasing.cancel()
    await app.state.providers.close()
    await app.state.pool.close()
    await app.state.redis.aclose()


app = FastAPI(
    title="Wiremit wallet API",
    version="1.0.0",
    lifespan=lifespan,
    redoc_url=None,
    docs_url="/v1/docs",
    openapi_url="/v1/openapi.json",
    description=__doc__ + "\n\nSign in with `POST /v1/auth/sign-in`. The session is a cookie, so everything else here then works.",
)
app.add_middleware(RequestContext)
errors.install(app)
for router in (
    general.router,
    auth.router,
    auth.me,
    identity.router,
    identity.profile,
    agents.router,
    money.router,
    sends.router,
    cards.router,
    cards.webhooks,
    staff.router,
):
    app.include_router(router)


# The ledger refuses what must not happen. Say why, in plain words.


@app.exception_handler(CheckViolation)
async def _refused(request: Request, exc: CheckViolation):
    if exc.diag.constraint_name != "ledger_no_overdraft":
        raise exc
    return errors.respond(request, 409, "not_enough_money", "You don't have enough money in your wallet for this")


@app.exception_handler(UniqueViolation)
async def _repeated(request: Request, exc: UniqueViolation):
    if exc.diag.constraint_name != "ledger_once":
        raise exc
    return errors.respond(request, 409, "already_done", "This has already been done")


for path in app.openapi()["paths"].values():
    for operation in path.values():
        if operation["responses"].pop("422", None):
            operation["responses"]["400"] = {"description": "Invalid input"}
