"""Typed configuration shared by every AeroTrace service.

Configuration comes from the process environment first, then from the nearest ``.env``
found walking up from the current working directory (repository root during
development). Secrets are never defaulted to production-looking values.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def find_env_file(start: Path | None = None, max_depth: int = 8) -> Path | None:
    """Walk up from ``start`` looking for a ``.env`` file; return ``None`` if absent."""
    current = (start or Path.cwd()).resolve()
    for _ in range(max_depth):
        candidate = current / ".env"
        if candidate.is_file():
            return candidate
        parent = current.parent
        if parent == current:
            return None
        current = parent
    return None


_ENV_FILE = find_env_file()


class ServiceSettings(BaseSettings):
    """Base settings. Each service subclasses it to declare its own database URL alias."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ----- service identity -----
    service_name: str = "aerotrace-service"
    service_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"
    log_dir: Path = Path("./logs")

    # Shown in the UI for every synthetic-data surface. Never blank in development.
    demo_data_label: str = "SYNTHETIC DATA - NOT FOR OPERATIONAL USE"

    # ----- data stores -----
    database_url: str = ""
    # Development convenience: create tables from models at startup. Off by default;
    # production uses Alembic migrations (see docs/DEPLOYMENT.md).
    auto_create_schema: bool = False
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_echo: bool = False
    db_pool_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    db_pool_recycle_seconds: int = Field(default=1800, ge=60)

    redis_url: str = "redis://localhost:6379/0"
    redis_timeout_seconds: float = Field(default=2.0, gt=0, le=30)

    # ----- event backbone -----
    kafka_enabled: bool = True
    kafka_bootstrap_servers: str = "localhost:19092"
    kafka_topic_prefix: str = "aerotrace"
    kafka_consumer_group_prefix: str = "aerotrace"
    kafka_max_retries: int = Field(default=5, ge=0, le=50)
    kafka_retry_backoff_ms: int = Field(default=1000, ge=0, le=60000)
    kafka_consumer_poll_timeout_ms: int = Field(default=1000, ge=100, le=30000)
    kafka_partitions: int = Field(default=3, ge=1, le=50)

    # ----- transactional outbox -----
    outbox_enabled: bool = True
    outbox_poll_interval_seconds: float = Field(default=1.0, gt=0, le=60)
    outbox_batch_size: int = Field(default=100, ge=1, le=1000)
    outbox_max_attempts: int = Field(default=10, ge=1, le=100)
    outbox_max_backoff_seconds: int = Field(default=60, ge=1, le=3600)

    # ----- identity / tokens -----
    jwt_issuer: str = "http://localhost:8001"
    jwt_audience: str = "aerotrace"
    jwt_algorithm: str = "RS256"
    jwt_key_id: str = "aerotrace-dev-1"
    jwt_private_key_path: Path = Path("./secrets/dev/jwt_private.pem")
    jwt_public_key_path: Path = Path("./secrets/dev/jwt_public.pem")
    access_token_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    refresh_token_ttl_seconds: int = Field(default=604800, ge=300, le=2592000)
    login_max_failed_attempts: int = Field(default=5, ge=1, le=100)
    login_lockout_seconds: int = Field(default=900, ge=30, le=86400)

    bootstrap_admin_email: str = "admin@aerotrace.local"
    bootstrap_admin_password: SecretStr = SecretStr("ChangeMe-Admin-123!")
    bootstrap_service_client_id: str = "svc-internal"
    bootstrap_service_client_secret: SecretStr = SecretStr("svc-internal-dev-secret")
    bootstrap_enabled: bool = True

    # ----- gateway -----
    cors_origins: str = "http://localhost:5173"
    rate_limit_per_minute: int = Field(default=120, ge=1, le=100000)
    request_max_bytes: int = Field(default=26214400, ge=1024)
    gateway_http_timeout_seconds: float = Field(default=30.0, gt=0, le=300)
    gateway_jwks_cache_ttl_seconds: int = Field(default=300, ge=10, le=3600)
    gateway_jwks_url: str = "http://localhost:8001/.well-known/jwks.json"
    identity_service_url: str = "http://localhost:8001"
    vehicle_service_url: str = "http://localhost:8002"
    audit_service_url: str = "http://localhost:8003"
    operations_service_url: str = "http://127.0.0.1:8005"
    inventory_service_url: str = "http://localhost:8004"

    # ----- object storage (later phases, configured now) -----
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: SecretStr = SecretStr("")
    minio_secure: bool = False
    minio_bucket_telemetry: str = "raw-telemetry"
    minio_bucket_reports: str = "reports"
    minio_bucket_documents: str = "documents"

    # ----- observability -----
    otel_sdk_disabled: bool = False
    otel_service_namespace: str = "aerotrace"
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"
    otel_traces_sampler: str = "parentbased_traceidratio"
    otel_traces_sampler_arg: float = Field(default=1.0, ge=0.0, le=1.0)
    prometheus_metrics_path: str = "/metrics"

    # ----- derived helpers -----
    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod", "staging"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def kafka_bootstrap_list(self) -> list[str]:
        return [server.strip() for server in self.kafka_bootstrap_servers.split(",") if server.strip()]

    def kafka_topic(self, domain: str, version: int = 1) -> str:
        return f"{self.kafka_topic_prefix}.{domain}.events.v{version}"

    def consumer_group(self, domain: str) -> str:
        return f"{self.kafka_consumer_group_prefix}.{domain}.consumer"

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        level = value.strip().upper()
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if level not in allowed:
            raise ValueError(f"log_level must be one of {sorted(allowed)}")
        return level

    @field_validator("log_dir", mode="before")
    @classmethod
    def _expand_log_dir(cls, value: Any) -> Any:
        if isinstance(value, str):
            return Path(value).expanduser()
        return value

    def model_post_init(self, context: Any) -> None:
        if self.is_production:
            if self.auto_create_schema or self.bootstrap_enabled:
                raise ValueError("Disable schema creation and development bootstrap before deployment")
            if self.service_name != "gateway" and self.service_name != "operations" and not self.database_url:
                raise ValueError("Production services require an explicit database URL")
            if "aerotrace_dev_password" in self.database_url:
                raise ValueError("Development database credentials prohibited in production")

    def public_dict(self) -> dict[str, Any]:
        """Configuration safe to expose on ``/api/v1/system/info`` (no secrets)."""
        return {
            "service": self.service_name,
            "version": self.service_version,
            "environment": self.app_env,
            "otel_enabled": not self.otel_sdk_disabled,
            "kafka_enabled": self.kafka_enabled,
            "demo_data_label": self.demo_data_label,
        }
