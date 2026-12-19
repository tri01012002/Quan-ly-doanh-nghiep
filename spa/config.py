"""Application settings (environment variables or .env)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


DEV_SECRET_KEY = "dev-only-secret-key-change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")

    APP_NAME: str = "Spa Platform"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "info"
    API_PREFIX: str = "/api/v1"
    ALLOWED_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # SQLite for local development; set a PostgreSQL DSN in production,
    # e.g. postgresql+psycopg://spa:spa@localhost:5432/spa
    DATABASE_URL: str = "sqlite:///./storage/spa.db"
    SQLALCHEMY_ECHO: bool = False

    REDIS_URL: str = ""

    SECRET_KEY: str = Field(default=DEV_SECRET_KEY, repr=False)
    # Fernet keys for secrets stored in the database (channel tokens, call centre keys), comma-separated:
    # the first encrypts, all decrypt (rotation). Empty: a fixed development key; refused in production.
    # New key: python scripts/rotate_secrets.py --new-key
    DATA_ENCRYPTION_KEYS: str = Field(default="", repr=False)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12

    # Booking engine
    DEFAULT_TIMEZONE: str = "Asia/Ho_Chi_Minh"
    BOOKING_HOLD_MINUTES: int = Field(default=10, ge=1, le=120)
    BOOKING_SLOT_STEP_MINUTES: int = Field(default=15, ge=5, le=60)
    BOOKING_MIN_LEAD_MINUTES: int = Field(default=0, ge=0)
    BOOKING_MAX_HORIZON_DAYS: int = Field(default=90, ge=1)

    # Where customers reach this server from the Internet (https://...), for links sent to them, such as the
    # feedback page after a visit. Empty: no link can be sent, feedback requests are skipped.
    PUBLIC_BASE_URL: str = ""
    # Feedback: ask this many hours after the service is marked done; the link works for FEEDBACK_VALID_DAYS.
    FEEDBACK_DELAY_HOURS: int = Field(default=2, ge=0, le=48)
    FEEDBACK_VALID_DAYS: int = Field(default=14, ge=1, le=60)

    # Attendance: minutes of tolerance before a check-in counts as late
    ATTENDANCE_GRACE_MINUTES: int = Field(default=5, ge=0, le=60)

    # LLM (used from P1 onward; see spa/core/llm/provider.py)
    LLM_PROVIDER: str = "none"
    OPENAI_API_KEY: str = Field(default="", repr=False)
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = ""
    OPENAI_TEMPERATURE: float = 0.4
    OPENAI_MAX_TOKENS: int = 1500
    LLM_TIMEOUT_SECONDS: float = 20.0
    LLM_MAX_RETRIES: int = 1

    # Claude (LLM_PROVIDER=anthropic). Empty key: the SDK falls back to ANTHROPIC_API_KEY in the
    # environment or an `ant auth login` profile.
    ANTHROPIC_API_KEY: str = Field(default="", repr=False)
    ANTHROPIC_MODEL: str = "claude-opus-5-5"
    # How hard the model thinks per step: low | medium | high | xhigh | max (low keeps chat replies quick)
    ANTHROPIC_EFFORT: str = "low"
    ANTHROPIC_MAX_TOKENS: int = Field(default=16000, ge=1024)
    ANTHROPIC_TIMEOUT_SECONDS: float = Field(default=60.0, gt=0)

    # Chat assistant (P1)
    # Optional persona name; replies always say it is a virtual assistant.
    AI_ASSISTANT_NAME: str = ""
    AI_MAX_TOOL_STEPS: int = Field(default=6, ge=1, le=12)
    AI_HISTORY_MESSAGES: int = Field(default=20, ge=4, le=100)
    AI_LEASE_SECONDS: int = Field(default=300, ge=10)

    # Meta (Messenger) app: webhook verify token and app secret for X-Hub-Signature-256
    META_VERIFY_TOKEN: str = Field(default="", repr=False)
    META_APP_SECRET: str = Field(default="", repr=False)
    META_GRAPH_URL: str = "https://graph.facebook.com/v21.0"
    # Messenger only allows normal replies within 24 hours of the customer's last message.
    MESSENGER_REPLY_WINDOW_HOURS: int = 24

    # Zalo OA webhook signature and API endpoints
    ZALO_APP_ID: str = ""
    ZALO_OA_SECRET_KEY: str = Field(default="", repr=False)
    ZALO_OA_API_URL: str = "https://openapi.zalo.me/v3.0/oa/message/cs"
    ZALO_ZNS_API_URL: str = "https://business.openapi.zalo.me/message/template"

    # Call centre (P2): recordings are downloaded here, then sent to speech-to-text and scored.
    CALL_RECORDINGS_DIR: str = "./storage/recordings"
    # Files attached to service records (X-rays, photos, signed consents): served only through the API.
    RECORD_FILES_DIR: str = "./storage/record_files"
    RECORD_FILE_MAX_BYTES: int = Field(default=15 * 1024 * 1024, ge=1024)
    CALL_RECORDING_MAX_BYTES: int = Field(default=50 * 1024 * 1024, ge=1024)
    # Speech-to-text for call recordings: none | fpt | openai_compatible
    #   fpt: FPT.AI speech-to-text (POST the audio file, header api_key).
    #   openai_compatible: any /audio/transcriptions endpoint (OpenAI, Groq, a self-hosted Whisper server).
    STT_PROVIDER: str = "none"
    STT_API_KEY: str = Field(default="", repr=False)
    STT_URL: str = "https://api.fpt.ai/hmi/asr/general"  # fpt
    STT_BASE_URL: str = "https://api.openai.com/v1"  # openai_compatible
    STT_MODEL: str = "whisper-1"  # openai_compatible
    STT_LANGUAGE: str = "vi"
    STT_TIMEOUT_SECONDS: float = Field(default=180.0, gt=0)

    # Outbox delivery
    OUTBOX_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=20)

    # Public web chat abuse limit: inbound messages per conversation per 10 minutes
    WEBCHAT_MAX_MESSAGES_PER_10_MIN: int = Field(default=30, ge=1)
    # New web chat conversations per client address per 10 minutes
    WEBCHAT_MAX_STARTS_PER_10_MIN: int = Field(default=10, ge=1)

    METRICS_ENABLED: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
