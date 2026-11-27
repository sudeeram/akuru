import math
from datetime import datetime
from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class TutorTextPilotScope(BaseModel):
    """An explicit student/subject/topic/version grant, never a wildcard."""
    student_id: UUID
    subject_id: str
    topic_id: UUID
    topic_content_version_id: UUID
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TutorTextPilot(TutorTextPilotScope):
    """Model-pinned Tutor release with explicitly evidenced additional grants."""
    additional_scopes: list[TutorTextPilotScope] = Field(default_factory=list, max_length=500)
    model: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)
    supplementary_prompt_version: str | None = None
    supplementary_evidence_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    mode: Literal["pilot", "standing"] = "pilot"
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def require_timezone(self):
        scopes = [self, *self.additional_scopes]
        keys = [(scope.student_id, scope.subject_id, scope.topic_id) for scope in scopes]
        if len(keys) != len(set(keys)):
            raise ValueError("Tutor pilot scopes must be unique per student, subject and topic")
        if self.mode == "pilot" and (self.expires_at is None or self.expires_at.tzinfo is None):
            raise ValueError("Tutor pilot expiry must include its timezone")
        if self.mode == "standing" and self.expires_at is not None:
            raise ValueError("Standing Tutor access cannot specify a pilot expiry")
        return self


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="AKURU_", extra="ignore", case_sensitive=False
    )

    environment: str = "development"
    public_host: str | None = None
    database_host: str = "127.0.0.1"
    database_port: int = 5432
    database_name: str = "akuru"
    database_user: str = "postgres"
    database_password: str = Field(repr=False)
    cors_origins: list[str] = [
        "http://localhost:5180", "http://127.0.0.1:5180",
        "http://localhost:5181", "http://127.0.0.1:5181",
    ]
    allowed_hosts: list[str] = ["localhost", "127.0.0.1"]
    cookie_secure: bool = False
    session_hours: int = Field(default=12, ge=1, le=168)
    login_attempt_limit: int = Field(default=8, ge=3, le=50)
    login_window_minutes: int = Field(default=15, ge=1, le=60)
    login_lock_minutes: int = Field(default=15, ge=1, le=1440)
    api_rate_limit_per_minute: int = Field(default=120, ge=10, le=10_000)
    auth_rate_limit_per_minute: int = Field(default=60, ge=3, le=1_000)
    family_ai_requests_per_day: int = Field(default=100, ge=1, le=100_000)
    family_ai_tokens_per_day: int = Field(default=500_000, ge=1_000, le=100_000_000)
    family_working_storage_bytes: int = Field(default=100 * 1024 * 1024, ge=1024 * 1024, le=10 * 1024 * 1024 * 1024)
    assessment_answer_retention_days: int = Field(default=730, ge=30, le=3650)
    working_file_retention_days: int = Field(default=90, ge=1, le=730)
    rejected_media_retention_days: int = Field(default=30, ge=1, le=365)
    audit_retention_days: int = Field(default=2190, ge=365, le=3650)
    operations_token: SecretStr | None = Field(default=None, repr=False)
    storage_backend: str = "local"
    local_storage_path: str = "/data/akuru/documents"
    max_document_bytes: int = Field(default=50 * 1024 * 1024, ge=1024, le=250 * 1024 * 1024)
    malware_scan_command: str = ""
    malware_scan_timeout_seconds: int = Field(default=30, ge=5, le=300)
    oci_object_namespace: str | None = None
    oci_object_bucket: str | None = None
    redis_url: str = Field(default="redis://127.0.0.1:6379/0", repr=False)
    document_queue_name: str = "akuru:documents"
    document_job_timeout_seconds: int = Field(default=120, ge=5, le=3600)
    document_job_memory_mb: int = Field(default=1536, ge=128, le=4096)
    document_max_pages: int = Field(default=500, ge=1, le=2000)
    extraction_version: str = "deterministic-v1"
    document_render_dpi: int = Field(default=240, ge=96, le=300)
    document_ocr_min_characters: int = Field(default=40, ge=0, le=1000)
    tesseract_command: str = "tesseract"
    ai_diagnostics_enabled: bool = False
    ai_diagnostics_capture_content: bool = False
    ai_diagnostics_directory: str = "/data/akuru/diagnostics/ai"
    ai_diagnostics_retention_days: int = Field(default=7, ge=1, le=30)
    ai_diagnostics_max_content_characters: int = Field(default=200000, ge=1000, le=500000)
    ai_diagnostics_max_file_bytes: int = Field(default=10*1024*1024, ge=1024*1024, le=50*1024*1024)
    ai_provider: str = "disabled"
    openai_api_key: SecretStr | None = Field(default=None, repr=False)
    openai_model: str | None = None
    openai_image_model: str = "gpt-image-1"
    openai_image_size: str = "1024x1024"
    openai_account_keys: dict[str, SecretStr] = Field(default_factory=dict, repr=False)
    ai_timeout_seconds: float = Field(default=45, ge=5, le=180)
    ai_max_retries: int = Field(default=2, ge=0, le=3)
    ai_max_concurrency: int = Field(default=2, ge=1, le=16)
    ai_max_pages_per_request: int = Field(default=8, ge=1, le=30)
    ai_max_input_characters: int = Field(default=80_000, ge=1_000, le=500_000)
    ai_max_image_bytes: int = Field(default=20 * 1024 * 1024, ge=1024, le=100 * 1024 * 1024)
    ai_max_output_tokens: int = Field(default=4_000, ge=100, le=32_000)
    evidence_ai_max_output_tokens: int = Field(default=8_000, ge=1_000, le=16_000)
    course_only_enrolment: bool = False
    student_coins_enforced: bool = False
    ai_usd_rates: dict[str, tuple[float, float]] = Field(default_factory=dict)
    tutor_text_pilot: TutorTextPilot | None = None
    tutor_supplementary_enabled: bool = False
    past_paper_auto_release_enabled: bool = True
    tutor_past_paper_chat_enabled: bool = False
    tutor_past_paper_chat_student_ids: list[UUID] = Field(default_factory=list)
    tutor_text_enabled: bool = False
    tutor_subject_chat_only: bool = True
    tutor_voice_enabled: bool = False
    tutor_tools_enabled: bool = False
    tutor_release_gates_required: bool = False
    tutor_realtime_model: str = "gpt-realtime"
    tutor_realtime_connection_seconds: int = Field(default=600, ge=60, le=3600)
    tutor_retrieval_min_score: float = Field(default=0.45, ge=0, le=1)
    worked_answers_enabled: bool = False
    assessment_drawing_suggestions_enabled: bool = False
    assessment_confidence_threshold: float = Field(default=0.75, ge=0, le=1)
    assessment_context_chunks: int = Field(default=12, ge=1, le=30)
    assessment_working_max_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=25 * 1024 * 1024)
    assessment_ocr_review_threshold: float = Field(default=0.85, ge=0, le=1)
    embedding_provider: str = "local"
    embedding_model: str = "akuru-local-v1"
    embedding_dimensions: int = Field(default=256, ge=64, le=3072)

    @model_validator(mode="after")
    def validate_ai_provider(self) -> "Settings":
        if any(not math.isfinite(rate) or rate < 0 for rates in self.ai_usd_rates.values() for rate in rates):
            raise ValueError("AKURU_AI_USD_RATES must contain finite, non-negative rates")
        if self.ai_provider not in {"disabled", "fake", "openai"}:
            raise ValueError("AKURU_AI_PROVIDER must be disabled, fake, or openai")
        if self.ai_provider == "openai" and (not self.openai_api_key or not self.openai_model):
            raise ValueError(
                "AKURU_OPENAI_API_KEY and AKURU_OPENAI_MODEL are required when AKURU_AI_PROVIDER=openai"
            )
        if self.embedding_provider not in {"local", "openai"}:
            raise ValueError("AKURU_EMBEDDING_PROVIDER must be local or openai")
        if self.embedding_dimensions != 256:
            raise ValueError("AKURU_EMBEDDING_DIMENSIONS must remain 256 for the current database schema")
        if self.embedding_provider == "openai" and not self.openai_api_key:
            raise ValueError("AKURU_OPENAI_API_KEY is required when AKURU_EMBEDDING_PROVIDER=openai")
        if self.openai_image_size not in {"1024x1024", "1024x1536", "1536x1024"}:
            raise ValueError("AKURU_OPENAI_IMAGE_SIZE is not supported")
        if self.environment == "production":
            if not self.tutor_release_gates_required:
                raise ValueError("AKURU_TUTOR_RELEASE_GATES_REQUIRED must be true in production")
            if not self.cookie_secure:
                raise ValueError("AKURU_COOKIE_SECURE must be true in production")
            if any(origin.startswith("http://") for origin in self.cors_origins):
                raise ValueError("Production CORS origins must use HTTPS")
            if any(host in {"*", "localhost", "127.0.0.1"} for host in self.allowed_hosts):
                raise ValueError("Production allowed hosts must contain only public hostnames")
            if not self.public_host:
                raise ValueError("AKURU_PUBLIC_HOST is required in production")
            if not self.operations_token:
                raise ValueError("AKURU_OPERATIONS_TOKEN is required in production")
            if not self.malware_scan_command:
                raise ValueError("AKURU_MALWARE_SCAN_COMMAND is required in production")
        return self

    def openai_account_key(self, alias: str) -> str | None:
        secret = self.openai_account_keys.get(alias.upper())
        return secret.get_secret_value() if secret else None

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.database_password,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )

    @property
    def server_database_url(self) -> URL:
        return self.database_url.set(database="postgres")


@lru_cache
def get_settings() -> Settings:
    return Settings()
