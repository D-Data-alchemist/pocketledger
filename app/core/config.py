from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "PocketLedger"
    database_url: str 
    test_database_url: str
    model_config = SettingsConfigDict(env_file=".env")


settings = Settings()