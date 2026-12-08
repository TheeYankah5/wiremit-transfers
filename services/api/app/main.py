"""The Wiremit transfers API."""
import logging
from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import Depends, FastAPI

from wiremit_common.kit import errors
from wiremit_common.kit.database import create_pool
from wiremit_common.kit.middleware import RequestContext

from .config import settings
from .routers import customers, health, transfers
from .security import require_key

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = settings
    app.state.pool = create_pool(settings)
    app.state.redis = redis.from_url(settings.redis_url, socket_timeout=0.5, socket_connect_timeout=0.5)
    await app.state.pool.open()     # does not wait for the database: /health reports it if it is down
    yield
    await app.state.pool.close()
    await app.state.redis.aclose()


app = FastAPI(title="Wiremit transfers API", version="1.0.0", lifespan=lifespan, redoc_url=None)
app.add_middleware(RequestContext)
errors.install(app)
app.include_router(health.router)
app.include_router(transfers.router, dependencies=[Depends(require_key)])
app.include_router(customers.router, dependencies=[Depends(require_key)])

# FastAPI's docs promise 422 for invalid input. We answer 400 (errors.py), so the docs should say so.
for path in app.openapi()["paths"].values():
    for operation in path.values():
        if operation["responses"].pop("422", None):
            operation["responses"]["400"] = {"description": "Invalid input"}
