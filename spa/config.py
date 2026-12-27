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

    # Sign-in lockout: this many wrong passwords / 2FA codes for one email (or from one address) within
    # LOGIN_LOCK_MINUTES lock it for the rest of that window. Behind a proxy, run uvicorn with
    # --proxy-headers --forwarded-allow-ips=<proxy> so the address is the visitor's, not the proxy's.
    LOGIN_MAX_FAILURES_PER_EMAIL: int = Field(default=5, ge=1, le=50)
    LOGIN_MAX_FAILURES_PER_IP: int = Field(default=20, ge=1, le=1000)
    LOGIN_LOCK_MINUTES: int = Field(default=15, ge=1, le=24 * 60)
    LOGIN_ATTEMPT_RETENTION_DAYS: int = Field(default=180, ge=7)
    # Who opened which customer or record, and lists taken out: kept this long.
    ACCESS_LOG_DAYS: int = Field(default=365, ge=30)
    # The internal assistant answers from its own rules. True: Claude/OpenAI may also word the answer, seeing only the
    # question (phone numbers and emails removed) and summary figures. Turn on only once the spa approved sending these out.
    ASSISTANT_USE_AI: bool = False
    # Two-step login: required for these roles when enforced. None = enforced in production only.
    MFA_ENFORCE: bool | None = None
    MFA_REQUIRED_ROLES: list[str] = ["owner", "manager", "accountant", "chief_accountant"]
    # Public lookup pages (/tra-cuu/<code>, /f/<token>): wrong codes per address per 10 minutes before 429.
    PUBLIC_LOOKUP_MAX_MISSES_PER_10_MIN: int = Field(default=20, ge=1)

    # Backups (scripts/backup.py): Fernet key for the backup files, separate from DATA_ENCRYPTION_KEYS.
    BACKUP_ENCRYPTION_KEY: str = Field(default="", repr=False)
    BACKUP_DIR: str = "./backups"
    BACKUP_KEEP_DAYS: int = Field(default=30, ge=1)
    BACKUP_COPY_DIR: str = ""
    # A scratch PostgreSQL database restore_check.py may wipe and restore into (never the live one).
    RESTORE_CHECK_DATABASE_URL: str = Field(default="", repr=False)

    # Booking engine
    DEFAULT_TIMEZONE: str = "Asia/Ho_Chi_Minh"
    BOOKING_HOLD_MINUTES: int = Field(default=10, ge=1, le=120)
    BOOKING_SLOT_STEP_MINUTES: int = Field(default=15, ge=5, le=60)
    BOOKING_MIN_LEAD_MINUTES: int = Field(default=0, ge=0)
    BOOKING_MAX_HORIZON_DAYS: int = Field(default=90, ge=1)

    # Where customers reach this server from the Internet (https://...), for links sent to them, such as the
    # feedback page after a visit. Empty: no link can be sent, feedback requests are skipped.
    PUBLIC_BASE_URL: str = ""
    # Customers' app (PWA): sign-in codes by SMS. SMS_PROVIDER: "" (none: in development the code is written
    # to the log and shown in the app, refused in production), "console" (development only) or "http" (POST
    # JSON {to, text, brandname} to SMS_API_URL with "Authorization: Bearer SMS_API_KEY"; adapt
    # spa/services/sms.py to your provider: eSMS, SpeedSMS, Viettel...). OTP by SMS needs a registered brandname.
    SMS_PROVIDER: str = ""
    SMS_API_URL: str = ""
    SMS_API_KEY: str = ""
    SMS_BRANDNAME: str = ""
    OTP_VALID_MINUTES: int = Field(default=5, ge=1, le=30)
    OTP_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=10)
    # Codes sent to one phone number per 15 minutes / per day, and from one IP address per hour.
    OTP_MAX_PER_PHONE_15_MIN: int = Field(default=3, ge=1)
    OTP_MAX_PER_PHONE_DAY: int = Field(default=10, ge=1)
    OTP_MAX_PER_IP_HOUR: int = Field(default=20, ge=1)
    CUSTOMER_TOKEN_DAYS: int = Field(default=30, ge=1, le=365)

    # Feedback: ask this many hours after the service is marked done; the link works for FEEDBACK_VALID_DAYS.
    FEEDBACK_DELAY_HOURS: int = Field(default=2, ge=0, le=48)
    FEEDBACK_VALID_DAYS: int = Field(default=14, ge=1, le=60)

    # A clinic's own website (spa/website.py): which one this server shows, and its branch when the name is not enough.
    WEBSITE: str = "danama"
    WEBSITE_DESIGN: str = ""  # another look of the same site: websites/<WEBSITE>-<WEBSITE_DESIGN>, e.g. "v2"
    WEBSITE_BRANCH_ID: str = ""
    WEBSITE_URL: str = ""  # its public address, e.g. https://nhakhoadanama.vn: canonical links, sitemap, share previews

    # The header the reverse proxy puts the visitor's address in, when it sets it itself and a visitor cannot
    # (Cloudflare: CF-Connecting-IP). Empty: the address of the connection.
    CLIENT_IP_HEADER: str = ""

    # Attendance: minutes of tolerance before a check-in counts as late
    ATTENDANCE_GRACE_MINUTES: int = Field(default=5, ge=0, le=60)

    # LLM (used from P1 onward; see spa/core/llm/provider.py)
    # none: staff answer every chat; rules: the built-in assistant without a model (spa/ai/rules.py, no key, no cost);
    # anthropic / openai: a language model.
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
    # Staff documents and chat attachments (README: giai đoạn 11). Back this folder up with the database.
    DRIVE_DIR: str = "./storage/drive"
    DRIVE_MAX_FILE_MB: int = 25
    DRIVE_QUOTA_MB: int = 5000
    # Push notifications for staff chat (Web Push, phase 11). VAPID_PRIVATE_KEY: the server's signing key (PEM, or the
    # raw 32-byte key in base64url); empty: one is made on first use and kept in VAPID_KEY_FILE (not in Git, keep it
    # with the backups; if it is lost, staff only switch notifications on again). VAPID_SUBJECT: how a push service can
    # reach whoever runs this server ("mailto:it@yourspa.vn" or an https URL); empty: PUBLIC_BASE_URL is used.
    VAPID_PRIVATE_KEY: str = Field(default="", repr=False)
    VAPID_KEY_FILE: str = "./storage/vapid_private.pem"
    VAPID_SUBJECT: str = ""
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
