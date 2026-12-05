"""Isolated E2E backend server runner using temporary SQLite storage.

This allows Playwright E2E tests to exercise the full FastAPI + ML + OR-Tools
backend and React frontend without modifying the production/demo Neon database.
"""

from __future__ import annotations

import atexit
import contextlib
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
fd, DB_PATH = tempfile.mkstemp(prefix="supplymesh_e2e_", suffix=".db")
os.close(fd)

os.environ["DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["DIRECT_DATABASE_URL"] = f"sqlite:///{DB_PATH}"
os.environ["APP_ENV"] = "test"
os.environ["CORS_ORIGINS"] = "http://127.0.0.1:4173,http://localhost:4173"
os.environ["JWT_SECRET_KEY"] = "e2e-test-secret-key-minimum-32-bytes-long!"
os.environ["MODEL_ARTIFACT_DIR"] = str(BACKEND_DIR / "app" / "ml" / "artifacts")

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import uvicorn  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.intelligence import ModelVersion  # noqa: E402


def _cleanup() -> None:
    with contextlib.suppress(Exception):
        engine.dispose()
    if os.path.exists(DB_PATH):
        with contextlib.suppress(OSError):
            os.remove(DB_PATH)


atexit.register(_cleanup)


def bootstrap_e2e_db() -> None:
    Base.metadata.create_all(bind=engine)
    artifact_dir = BACKEND_DIR / "app" / "ml" / "artifacts"
    with SessionLocal() as db:
        for meta_file, model_file in [
            ("demand_forecast_metadata.json", "demand_forecast_model.joblib"),
            ("delay_classifier_metadata.json", "delay_classifier_model.joblib"),
        ]:
            meta_path = artifact_dir / meta_file
            if not meta_path.exists():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            db.add(
                ModelVersion(
                    model_name=meta["model_name"],
                    model_type=meta["model_type"],
                    version=meta["version"],
                    dataset_source=meta["dataset_source"],
                    dataset_hash=meta["dataset_hash"],
                    artifact_path=str(artifact_dir / model_file),
                    training_date=datetime.fromisoformat(meta["training_date"]),
                    metrics_json={
                        "display_name": meta["display_name"],
                        "validation_metrics": meta["validation_metrics"],
                        "test_metrics": meta["test_metrics"],
                        "model_comparison": meta["model_comparison"],
                        "feature_importance": meta.get("feature_importance", []),
                    },
                    is_active=True,
                )
            )
        db.commit()


if __name__ == "__main__":
    bootstrap_e2e_db()
    port = int(os.environ.get("E2E_BACKEND_PORT", "8011"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
