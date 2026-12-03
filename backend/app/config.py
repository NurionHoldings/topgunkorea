from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = ""
    session_secret: str = ""
    operator_email: str = ""
    operator_password: str = ""
    app_env: str = "local"
    session_hours: int = 8
    cors_origins: str = "http://127.0.0.1:4173,http://localhost:3000"
    login_limit: int = 5
    login_lock_minutes: int = 15
    arkaon_core_url: str = ""
    arkaon_platform_id: str = "topgunkorea"
    arkaon_platform_key: str = ""

    @property
    def origins(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def sqlalchemy_url(self) -> str:
        return normalize_database_url(self.database_url)


@lru_cache
def get_settings() -> Settings:
    return Settings()
