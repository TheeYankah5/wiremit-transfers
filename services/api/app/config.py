"""Settings. Every value comes from an environment variable of the same name (see .env.example)."""
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "wiremit"
    db_user: str = "wiremit_api"
    db_password: str            # no default: the service refuses to start without one
    redis_url: str = "redis://localhost:6379/0"
    api_key: str = ""           # empty: no key needed (security.py)

    # Per caller (IP address).
    rate_limit_create: str = "10/min"
    rate_limit_cancel: str = "20/min"
    rate_limit_read: str = "240/min"


settings = Settings()
