from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = Path(os.getenv("MODEL_CONFIG_PATH", BACKEND_DIR / "model_config.json"))
DEFAULT_DB_PATH = Path(os.getenv("SIGNATURE_DB_PATH", BACKEND_DIR / "data" / "signatures.db"))
DEFAULT_UPLOAD_ROOT = Path(os.getenv("UPLOAD_ROOT", BACKEND_DIR / "uploads"))

ALLOWED_CATEGORIES = frozenset({"samples", "verifications", "preprocessed", "stages"})
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KB


@dataclass(frozen=True)
class ModelConfig:
    model_version: str
    backbone: str
    embedding_dim: int
    input_size: tuple[int, int]
    mode_input: str
    min_area_ratio: float
    t_eer: float
    t_bawah: float
    t_atas: float
    d_genuine_max: float
    d_forged_min: float
    weights_path: Path

    @property
    def thresholds_dict(self) -> dict[str, float]:
        return {
            "t_bawah": self.t_bawah,
            "t_atas": self.t_atas,
            "t_eer": self.t_eer,
            "d_genuine_max": self.d_genuine_max,
            "d_forged_min": self.d_forged_min,
        }


def load_model_config(config_path: Path | None = None) -> ModelConfig:
    path = Path(config_path or DEFAULT_CONFIG_PATH)
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))

    mode_input = data["mode_input"]
    if mode_input not in {"binary", "grayscale_bg_removed"}:
        raise ValueError(f"Unsupported mode_input: {mode_input}")

    raw_weights = Path(data["weights_path"])
    weights_path = raw_weights if raw_weights.is_absolute() else (path.parent / raw_weights)

    w, h = data["input_size"]
    return ModelConfig(
        model_version=str(data["model_version"]),
        backbone=str(data["backbone"]),
        embedding_dim=int(data["embedding_dim"]),
        input_size=(int(w), int(h)),
        mode_input=mode_input,
        min_area_ratio=float(data["min_area_ratio"]),
        t_eer=float(data["t_eer"]),
        t_bawah=float(data["t_bawah"]),
        t_atas=float(data["t_atas"]),
        d_genuine_max=float(data["d_genuine_max"]),
        d_forged_min=float(data["d_forged_min"]),
        weights_path=weights_path,
    )


def ensure_storage_dirs(upload_root: Path = DEFAULT_UPLOAD_ROOT) -> None:
    for category in ALLOWED_CATEGORIES:
        (upload_root / category).mkdir(parents=True, exist_ok=True)
