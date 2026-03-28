import os
from dotenv import load_dotenv

load_dotenv()

_SUPPORTED_LLM_PROVIDERS = ("gemini", "anthropic")


def _require(key: str) -> str:
    value = os.getenv(key)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {key}")
    return value


class Config:
    TWILIO_ACCOUNT_SID: str = _require("TWILIO_ACCOUNT_SID")
    TWILIO_AUTH_TOKEN: str = _require("TWILIO_AUTH_TOKEN")
    TWILIO_PHONE_NUMBER: str = _require("TWILIO_PHONE_NUMBER")
    GOOGLE_API_KEY: str = _require("GOOGLE_API_KEY")
    SERVER_URL: str = _require("SERVER_URL")
    PORT: int = int(os.getenv("PORT", "8000"))

    # LLM provider: "gemini" (default) or "anthropic"
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "gemini")

    # Demo mode: fix the outbound phone number regardless of what the caller requests.
    # Leave empty to accept the number from the API request.
    DEMO_PHONE_NUMBER: str = os.getenv("DEMO_PHONE_NUMBER", "")

    # Required only when LLM_PROVIDER=anthropic
    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")

    def __post_init__(self):
        if self.LLM_PROVIDER not in _SUPPORTED_LLM_PROVIDERS:
            raise RuntimeError(
                f"LLM_PROVIDER={self.LLM_PROVIDER!r} is not supported. "
                f"Choose from {_SUPPORTED_LLM_PROVIDERS}"
            )
        if self.LLM_PROVIDER == "anthropic" and not self.ANTHROPIC_API_KEY:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic"
            )


config = Config()
