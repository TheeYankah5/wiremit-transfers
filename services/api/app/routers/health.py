import asyncio

import psycopg
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health(request: Request):
    """Is the service up, and can it reach its database?"""
    try:
        async with asyncio.timeout(4), request.app.state.pool.connection() as connection:
            await connection.execute("SELECT 1")
    except (psycopg.Error, TimeoutError):
        return JSONResponse({"status": "error", "message": "The database cannot be reached"}, status_code=503)
    return {"status": "ok"}
