"""Configuration settings for the PharmaTrace AI microservice."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


AI_SERVICE_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(AI_SERVICE_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_service_host: str = "127.0.0.1"
    ai_service_port: int = 8000
    ai_service_token: str = ""
    model_artifact_path: str = "artifacts/model_v1"
    contract_version: str = "1.0"
    anomaly_score_threshold: float = 0.55
    max_request_bytes: int = 5 * 1024 * 1024
    log_level: str = "INFO"

    def resolved_artifact_dir(self) -> Path:
        """Resolve model artifact directory relative to ai-service root."""
        path = Path(self.model_artifact_path)
        if not path.is_absolute():
            path = AI_SERVICE_ROOT / path
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
