import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib

from app.core.config import get_settings


class ArtifactRegistry:
    """Safely load verified internal ML bundles and metadata manifests."""

    def __init__(self, artifact_dir: Path) -> None:
        self.artifact_dir = artifact_dir

    def _load_bundle_and_meta(
        self, model_file: str, meta_file: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        m_path = self.artifact_dir / model_file
        j_path = self.artifact_dir / meta_file
        if not m_path.exists() or not j_path.exists():
            raise FileNotFoundError(f"ML artifact missing in {self.artifact_dir}: {model_file}")
        meta = json.loads(j_path.read_text(encoding="utf-8"))
        bundle = joblib.load(m_path)
        if not isinstance(bundle, dict) or "pipeline" not in bundle:
            raise ValueError(f"Incompatible ML artifact structure in {m_path}")
        return bundle, meta

    def get_demand_model(self) -> tuple[dict[str, Any], dict[str, Any]]:
        return self._load_bundle_and_meta(
            "demand_forecast_model.joblib", "demand_forecast_metadata.json"
        )

    def get_delay_model(self) -> tuple[dict[str, Any], dict[str, Any]]:
        return self._load_bundle_and_meta(
            "delay_classifier_model.joblib", "delay_classifier_metadata.json"
        )

    def check_readiness(self) -> tuple[bool, str]:
        try:
            self.get_demand_model()
            self.get_delay_model()
            return True, "loaded_and_compatible"
        except Exception as exc:
            return False, f"unavailable: {type(exc).__name__}"


@lru_cache
def get_artifact_registry() -> ArtifactRegistry:
    settings = get_settings()
    return ArtifactRegistry(Path(settings.model_artifact_dir))
