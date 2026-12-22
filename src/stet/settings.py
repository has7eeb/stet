"""Settings come from the environment, or from a local `.env` file that is never committed."""

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="STET_", env_file=".env", extra="ignore")

    # Used only on a developer's machine, to create tables and load documents. The live server never has it.
    owner_url: SecretStr | None = None
    # The live server's login. It can read only what the row rules allow.
    app_url: SecretStr | None = None


@lru_cache
def settings() -> Settings:
    return Settings()
