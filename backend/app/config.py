from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    session_secret: str = ""
    operator_email: str = ""
    operator_password: str = ""
    operator_totp_secret: str = ""
    session_hours: int = 8
    cors_origins: str = "http://127.0.0.1:4173,http://localhost:3000"
    login_limit: int = 5
    login_lock_minutes: int = 15

    @property
    def origins(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
