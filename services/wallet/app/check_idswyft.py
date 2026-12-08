"""Are identity checks connected to a real Idswyft?  make idswyft-check"""

import httpx2

from .config import settings

if not settings.idswyft_base_url:
    print("No. Identity checks use the pretend Idswyft. To connect: IDSWYFT_BASE_URL and IDSWYFT_API_KEY in .env, then make up.")
else:
    try:
        # A check that does not exist: we only want to know whether the key gets us in.
        answer = httpx2.get(
            f"{settings.idswyft_url}/api/v2/verify/00000000-0000-0000-0000-000000000000/status",
            headers={"X-API-Key": settings.idswyft_api_key},
            timeout=15,
        )
        if answer.status_code in (401, 403):
            print(f"No. {settings.idswyft_url} refused the key.")
        elif answer.status_code >= 500:
            print(f"No. {settings.idswyft_url} has a problem (HTTP {answer.status_code}).")
        else:
            print(f"Yes. {settings.idswyft_url} accepted the key.")
    except httpx2.HTTPError as exc:
        print(f"No. {settings.idswyft_url} cannot be reached ({type(exc).__name__}).")
