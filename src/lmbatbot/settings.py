from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    TELEGRAM_TOKEN: str = Field(default=...)
    DB_URL: str = Field(default="sqlite://")
    GLOBAL_PVT_NOTIFICATION_USERS: list[tuple[str, int]] = Field(default=[])

    # The /tldr command is disabled when these are not set
    TLDR_CHAT_IDS: list[int] = Field(default=[])
    LLM_BASE_URL: str = Field(default="")
    LLM_API_KEY: SecretStr = Field(default=SecretStr(""))
    LLM_MODEL: str = Field(default="")

    TLDR_RETENTION_DAYS: int = Field(default=7, ge=1, le=365)

    @property
    def _tldr_required_settings(self) -> tuple[bool, ...]:
        return (
            bool(self.TLDR_CHAT_IDS),
            bool(self.LLM_BASE_URL),
            bool(self.LLM_API_KEY.get_secret_value()),
            bool(self.LLM_MODEL),
        )

    @property
    def tldr_enabled(self) -> bool:
        return all(self._tldr_required_settings)

    @model_validator(mode="after")
    def _check_tldr_settings(self) -> Self:
        if any(self._tldr_required_settings) and not self.tldr_enabled:
            msg = "TLDR_CHAT_IDS, LLM_BASE_URL, LLM_API_KEY and LLM_MODEL must be set together"
            raise ValueError(msg)
        return self


settings = Settings()
