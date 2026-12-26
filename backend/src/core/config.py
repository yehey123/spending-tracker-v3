from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/spending_tracker"

    # Runtime connection URL used by the app (non-superuser role so RLS is enforced).
    # Falls back to database_url when not set (e.g. local dev without a separate app role).
    app_db_url: str | None = None

    # Exchange rate SQLite cache
    rates_db_path: str = "/data/rates/exchange_rates.db"

    # OCR defaults — overridable from the DB settings table at runtime
    ocr_provider: str = "tesseract"  # tesseract | claude | openai
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None

    # Model selection — applies to whichever OCR/AI provider is active
    ai_model: str | None = None
    gemini_api_key: str | None = None
    google_project_id: str | None = None   # Vertex AI project
    google_location: str = "us-central1"  # Vertex AI region

    # Ollama (OCR_PROVIDER=ollama) — any OpenAI-compatible /v1 endpoint. Default = the
    # opt-in compose service (`docker compose --profile ollama up`). Point it at
    # http://host.docker.internal:11434/v1 for native Ollama on the host (Metal GPU on macOS),
    # or at an external server.
    ollama_base_url: str = "http://ollama:11434/v1"

    # Account fingerprinting — must be ≥ 32 chars when account numbers are stored
    app_secret: str = ""

    # Environment — set APP_ENV=development to enable dev-only features (e.g. dev_mode)
    app_env: str = "production"

    # Shared-secret API auth — empty string disables auth (dev only)
    api_token: str = ""

    # Comma-separated list of allowed CORS origins; empty falls back to dev/Capacitor defaults
    cors_origins: str = ""

    # JWT signing secret (core/auth.py). Must be ≥ 32 chars in production.
    jwt_secret: str = ""

    # Registration is invite-only unless this is true. Local dev / E2E only —
    # never enable it on a public deployment.
    allow_open_registration: bool = False

    # Wrong passwords allowed per account before login locks, and for how many days the
    # count and the lock last. A correct login or an admin unlock clears both.
    login_max_attempts: int = 5
    login_lock_days: int = 30

    # Access-token lifetime in minutes (env ACCESS_TOKEN_EXPIRE_MINUTES). Default 15.
    access_token_expire_minutes: int = 15

    # HMAC secret for admin approve/deny email links (E11, RULE-SEC-03).
    # Independent of jwt_secret; ≥ 32 chars in production. No fallback.
    admin_link_secret: str = ""

    # Gmail SMTP (E11 — invite gate)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""          # e.g. spendingtracker.noreply@gmail.com
    smtp_password: str = ""      # Gmail App Password (16-char, no spaces)
    # Inbox that receives access requests (env OPERATOR_EMAIL). Empty falls back to smtp_user.
    operator_email: str = ""

    # Public base URL used in email links (E11). Set in production env.
    app_base_url: str = "http://localhost:8000"

    # Google OAuth (E12)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"

    # Upstash Redis — for async OCR queue (set to empty string to disable)
    upstash_redis_url: str | None = None


settings = Settings()
