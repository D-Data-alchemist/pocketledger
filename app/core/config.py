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


settings = Settings()
