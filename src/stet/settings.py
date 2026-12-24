"""Settings come from the environment, or from a local `.env` file that is never committed."""

from functools import lru_cache
from typing import Literal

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
    # A second checker that can only remove sentences. "local" is the open model of scripts/shrink_model.py, which is
    # free and needs about 600 MB of memory. "paid" is one more call for each answer. The rules alone let too many
    # wrong sentences through (docs/answer-checks.md), so "off" is for tests and comparisons.
    second_check: Literal["off", "local", "paid"] = "local"
    # Looks further when the first answer does not cover the question. Costs up to one penny. It gave more right answers
    # than the simple way (docs/investigator.md).
    investigations: bool = True
    # Keeps the daily count of a visitor's questions right when the server restarts. Any long random text. A server
    # behind another one does not start with a key and without this.
    visitor_secret: SecretStr | None = None
    # How many servers stand between the visitor and this one. Cloud Run is one. It decides which address is believed.
    proxies: int = 0


@lru_cache
def settings() -> Settings:
    return Settings()
