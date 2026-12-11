from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Companion database only. Never the legacy database.
    database_url: str = ""


settings = Settings()
