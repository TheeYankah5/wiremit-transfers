"""Settings. Every value comes from an environment variable of the same name (see .env.example)."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "wiremit"
    db_user: str = "wiremit_wallet"
    db_password: str
    redis_url: str = "redis://localhost:6379/0"

    secret_key: str  # for hashing ID numbers and collection codes
    webhook_secret: str  # shared with the card issuer, to sign messages
    https_only: bool = False  # turn on wherever there is HTTPS

    # The providers. Out of the box they are all pretend (services/sandbox).
    sandbox: bool = True
    demo_password: str = ""  # the demo accounts' password, shown on the sign-in page. Sandbox only
    sandbox_url: str = "http://sandbox:8000/sandbox"
    # Identity checks: set both to use a real Idswyft server instead of the pretend one.
    idswyft_base_url: str = ""
    idswyft_api_key: str = ""

    rate_limit_read: str = "240/min"
    rate_limit_money: str = "60/min"
    rate_limit_auth: str = "30/min"  # per IP address
    rate_limit_sign_in: str = "5/min"  # per phone number
    rate_limit_sms_code: str = "20/hour"  # per phone number
    rate_limit_claim: str = "10/hour"  # wrong or right collection codes, per phone number
    rate_limit_voucher: str = "10/hour"  # voucher codes tried, per customer
    rate_limit_verify: str = "10/hour"  # identity checks, per person

    @property
    def idswyft_url(self) -> str:
        return (self.idswyft_base_url or f"{self.sandbox_url}/idswyft").rstrip("/")


settings = Settings()
