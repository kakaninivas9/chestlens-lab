from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "ChestLens Lab"
    environment: str = "development"

    # Security
    jwt_secret_key: str = "CHANGE_ME_IN_PRODUCTION"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120

    # Database (PostgreSQL in production/Docker; SQLite supported for isolated tests)
    database_url: str = "postgresql+psycopg://chestlens:chestlens@postgres:5432/chestlens"

    # Private S3-compatible object storage
    s3_endpoint_url: str = "http://minio:9000"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_bucket_name: str = "chestlens-private"
    s3_region: str = "us-east-1"
    # Optional local directory for unit tests when s3_endpoint_url starts with "local://"
    local_storage_dir: str = "./data/uploads"

    # Upload & rate limits
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_batch_images: int = 20
    max_image_pixels: int = 40_000_000
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60

    # ML checkpoint (leave empty if no trained checkpoint is mounted)
    model_checkpoint_path: str = ""
    model_version: str = "unconfigured"
    inference_timeout_seconds: int = 30

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Optional initial admin seed (only if explicitly set in env)
    seed_admin_email: str = ""
    seed_admin_password: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
