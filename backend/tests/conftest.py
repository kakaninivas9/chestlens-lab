import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Ensure backend root is on sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test.db"
    storage_dir = tmp_path / "uploads"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["S3_ENDPOINT_URL"] = "local://test"
    os.environ["LOCAL_STORAGE_DIR"] = str(storage_dir)
    os.environ["JWT_SECRET_KEY"] = "test-secret-key-at-least-32-chars-long"
    os.environ["MODEL_CHECKPOINT_PATH"] = ""
    os.environ["SEED_ADMIN_EMAIL"] = "admin@chestlens.test"
    os.environ["SEED_ADMIN_PASSWORD"] = "AdminPass123!"
    os.environ["RATE_LIMIT_REQUESTS"] = "500"

    from app.config import get_settings
    get_settings.cache_clear()

    from app import database
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    database.engine = create_engine(
        os.environ["DATABASE_URL"],
        connect_args={"check_same_thread": False},
    )
    database.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=database.engine)
    database.Base.metadata.create_all(bind=database.engine)

    from app.ml.model import model_service
    model_service.load_from_settings()

    from app.rate_limit import rate_limiter
    rate_limiter.reset()

    from app.main import create_app
    app = create_app()
    with TestClient(app) as tc:
        yield tc, storage_dir
