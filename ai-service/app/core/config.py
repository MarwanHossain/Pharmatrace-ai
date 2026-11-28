"""Application configuration for PharmaTrace AI Service."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(SERVICE_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    AI_SERVICE_TOKEN: str = "local-dev-ai-service-token-change-me"
    MODEL_ARTIFACT_PATH: str = "artifacts/model_v1"
    LOG_LEVEL: str = "INFO"
    SERVICE_NAME: str = "pharmatrace-ai-service"
    SERVICE_VERSION: str = "1.0.0"

    @property
    def resolved_artifact_dir(self) -> Path:
        p = Path(self.MODEL_ARTIFACT_PATH)
        return p if p.is_absolute() else (SERVICE_ROOT / p)


settings = Settings()
