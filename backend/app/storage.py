from pathlib import Path
import boto3
from botocore.client import Config
from botocore.exceptions import ClientError
from app.config import get_settings


class ObjectStorage:
    """Private S3-compatible object storage wrapper (MinIO / AWS S3).

    Supports a `local://` endpoint prefix solely for isolated unit tests and
    local offline runs where Docker/MinIO is unavailable.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self.bucket = settings.s3_bucket_name
        self.is_local = settings.s3_endpoint_url.startswith("local://")
        self.local_root = Path(settings.local_storage_dir).resolve()
        if self.is_local:
            self.local_root.mkdir(parents=True, exist_ok=True)
            self._client = None
        else:
            self._client = boto3.client(
                "s3",
                endpoint_url=settings.s3_endpoint_url,
                aws_access_key_id=settings.s3_access_key_id,
                aws_secret_access_key=settings.s3_secret_access_key,
                region_name=settings.s3_region,
                config=Config(signature_version="s3v4"),
            )

    def _safe_local_path(self, key: str) -> Path:
        candidate = (self.local_root / key).resolve()
        if not str(candidate).startswith(str(self.local_root)):
            raise ValueError("Invalid storage key path.")
        return candidate

    def ensure_bucket(self) -> None:
        if self.is_local:
            self.local_root.mkdir(parents=True, exist_ok=True)
            return
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self.bucket)

    def put_bytes(self, key: str, data: bytes, content_type: str) -> None:
        if self.is_local:
            path = self._safe_local_path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return
        self.ensure_bucket()
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            ACL="private",
        )

    def get_bytes(self, key: str) -> bytes:
        if self.is_local:
            path = self._safe_local_path(key)
            if not path.exists():
                raise FileNotFoundError(f"Object {key} not found.")
            return path.read_bytes()
        resp = self._client.get_object(Bucket=self.bucket, Key=key)
        return resp["Body"].read()

    def delete_object(self, key: str) -> None:
        if self.is_local:
            path = self._safe_local_path(key)
            if path.exists():
                path.unlink()
            return
        self._client.delete_object(Bucket=self.bucket, Key=key)


def get_storage() -> ObjectStorage:
    return ObjectStorage()
