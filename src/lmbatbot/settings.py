from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    TELEGRAM_TOKEN: str = Field(default=...)
    DB_URL: str = Field(default="sqlite://")
    GLOBAL_PVT_NOTIFICATION_USERS: list[tuple[str, int]] = Field(default=[])

    # OpenAI-compatible API used by /tldr, the command is disabled when these are not set
    LLM_BASE_URL: str = Field(default="")
    LLM_API_KEY: SecretStr = Field(default=SecretStr(""))
    LLM_MODEL: str = Field(default="")
    TLDR_RETENTION_DAYS: int = Field(default=7, ge=1, le=365)

    @property
    def tldr_enabled(self) -> bool:
        return bool(self.LLM_BASE_URL and self.LLM_API_KEY.get_secret_value() and self.LLM_MODEL)

    @model_validator(mode="after")
    def _check_llm_settings(self) -> Self:
        if not self.tldr_enabled and (self.LLM_BASE_URL or self.LLM_API_KEY.get_secret_value() or self.LLM_MODEL):
            msg = "LLM_BASE_URL, LLM_API_KEY and LLM_MODEL must be set together"
            raise ValueError(msg)
        return self


settings = Settings()
