from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


ASSESSMENT_NUMBER = "+18054398008"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    twilio_account_sid: str = Field(default="", alias="TWILIO_ACCOUNT_SID")
    twilio_auth_token: str = Field(default="", alias="TWILIO_AUTH_TOKEN")
    twilio_from_number: str = Field(default="", alias="TWILIO_FROM_NUMBER")
    public_base_url: str = Field(default="", alias="PUBLIC_BASE_URL")
    pgai_test_number: str = Field(default=ASSESSMENT_NUMBER, alias="PGAI_TEST_NUMBER")
    openai_realtime_model: str = Field(default="gpt-realtime-2", alias="OPENAI_REALTIME_MODEL")
    openai_transcribe_model: str = Field(default="gpt-4o-transcribe", alias="OPENAI_TRANSCRIBE_MODEL")
    openai_realtime_voice: str = Field(default="marin", alias="OPENAI_REALTIME_VOICE")
    openai_realtime_url: str = Field(
        default="wss://api.openai.com/v1/realtime", alias="OPENAI_REALTIME_URL"
    )
    call_output_dir: Path = Field(default=Path("calls"), alias="CALL_OUTPUT_DIR")

    @field_validator("pgai_test_number")
    @classmethod
    def validate_assessment_number(cls, value: str) -> str:
        normalized = value.replace("-", "").replace(" ", "")
        if normalized != ASSESSMENT_NUMBER:
            raise ValueError(f"PGAI_TEST_NUMBER must be {ASSESSMENT_NUMBER}")
        return normalized

    @field_validator("public_base_url")
    @classmethod
    def trim_public_url(cls, value: str) -> str:
        return value.rstrip("/")

    def require_calling_config(self) -> None:
        missing = [
            name
            for name, value in {
                "TWILIO_ACCOUNT_SID": self.twilio_account_sid,
                "TWILIO_AUTH_TOKEN": self.twilio_auth_token,
                "TWILIO_FROM_NUMBER": self.twilio_from_number,
                "PUBLIC_BASE_URL": self.public_base_url,
            }.items()
            if not value
        ]
        if missing:
            raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")

    def require_realtime_config(self) -> None:
        if not self.openai_api_key:
            raise RuntimeError("Missing required environment variable: OPENAI_API_KEY")

    @property
    def public_ws_base_url(self) -> str:
        if self.public_base_url.startswith("https://"):
            return "wss://" + self.public_base_url.removeprefix("https://")
        if self.public_base_url.startswith("http://"):
            return "ws://" + self.public_base_url.removeprefix("http://")
        return self.public_base_url


@lru_cache
def get_settings() -> Settings:
    return Settings()
