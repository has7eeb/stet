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
    # Without this key no paid model is ever called. It is never read from any other place, so nobody pays by accident.
    anthropic_key: SecretStr | None = None
    # Keeps the daily count of a visitor's questions right when the server restarts. Any long random text.
    visitor_secret: SecretStr | None = None
    # How many servers stand between the visitor and this one. Cloud Run is one. It decides which address is believed.
    proxies: int = 0


@lru_cache
def settings() -> Settings:
    return Settings()
