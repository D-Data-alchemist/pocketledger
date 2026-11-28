from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "PocketLedger"
    database_url: str
    test_database_url: str | None = None

    # Auth
    secret_key: str
    access_token_expire_minutes: int = 30
    jwt_algorithm: str = "HS256"

    # Business limits (all money is integer kobo)
    max_transaction_kobo: int = 100_000_000  # ₦1,000,000 per operation

    model_config = SettingsConfigDict(env_file=".env")

    @field_validator("database_url", "test_database_url")
    @classmethod
    def use_psycopg_driver(cls, url: str | None) -> str | None:
        """Hosts like Render give 'postgresql://' or 'postgres://' URLs; we need the psycopg 3 driver."""
        if url is None:
            return None
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


settings = Settings()
