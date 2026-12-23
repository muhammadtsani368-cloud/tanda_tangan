from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torchvision import models

from .config import ModelConfig

logger = logging.getLogger(__name__)

EPS = 1e-12
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(3, 1, 1)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(3, 1, 1)


def l2_normalize(vec: np.ndarray, eps: float = EPS) -> np.ndarray:
    arr = np.asarray(vec, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(arr))
    return (arr / max(norm, eps)).astype(np.float32)


def compute_mean_embedding(embeddings: list[np.ndarray], eps: float = EPS) -> np.ndarray:
    if not embeddings:
        raise ValueError("embeddings tidak boleh kosong")
    normed = [l2_normalize(e, eps=eps) for e in embeddings]
    mean_vec = np.mean(np.stack(normed, axis=0), axis=0)
    return l2_normalize(mean_vec, eps=eps)


def cosine_distance(a: np.ndarray, b: np.ndarray) -> float:
    na = l2_normalize(a)
    nb = l2_normalize(b)
    sim = float(np.clip(np.dot(na, nb), -1.0, 1.0))
    return float(np.clip(1.0 - sim, 0.0, 2.0))


def distance_to_score(distance: float) -> float:
    return float(np.clip((1.0 - distance / 2.0) * 100.0, 0.0, 100.0))


def score_to_distance(score: float) -> float:
    return float(np.clip(2.0 * (1.0 - score / 100.0), 0.0, 2.0))


def classify_decision(similarity_score: float, t_bawah: float, t_atas: float) -> str:
    if similarity_score > t_atas:
        return "GENUINE"
    if similarity_score < t_bawah:
        return "FORGED"
    return "UNCERTAIN"


def prepare_image_tensor(gray_2d: np.ndarray) -> torch.Tensor:
    """Duplicate 1-channel uint8 image to 3-channel RGB and apply ImageNet mean/std normalization."""
    arr = np.asarray(gray_2d, dtype=np.float32) / 255.0
    rgb = np.stack([arr, arr, arr], axis=0)
    rgb = (rgb - IMAGENET_MEAN) / IMAGENET_STD
    return torch.from_numpy(rgb).unsqueeze(0)


class SiameseEmbeddingNet(nn.Module):
    def __init__(self, backbone: str = "resnet18", embedding_dim: int = 128, pretrained: bool = True) -> None:
        super().__init__()
        if backbone == "resnet18":
            weights = models.ResNet18_Weights.DEFAULT if pretrained else None
            net = models.resnet18(weights=weights)
            in_features = net.fc.in_features
            net.fc = nn.Linear(in_features, embedding_dim)
            self.encoder = net
        elif backbone == "mobilenet_v2":
            weights = models.MobileNet_V2_Weights.DEFAULT if pretrained else None
            net = models.mobilenet_v2(weights=weights)
            in_features = net.classifier[1].in_features
            net.classifier[1] = nn.Linear(in_features, embedding_dim)
            self.encoder = net
        else:
            raise ValueError(f"Unsupported backbone: {backbone}")

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        emb = self.encoder(x)
        norms = emb.norm(p=2, dim=-1, keepdim=True).clamp(min=EPS)
        return emb / norms


class SignatureInferenceEngine:
    def __init__(self, config: ModelConfig, device: str | None = None) -> None:
        self.config = config
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        has_weights = config.weights_path.is_file()

        # Avoid downloading ImageNet weights when trained checkpoint already exists.
        self.model = SiameseEmbeddingNet(
            backbone=config.backbone,
            embedding_dim=config.embedding_dim,
            pretrained=not has_weights,
        ).to(self.device)

        if has_weights:
            state = torch.load(config.weights_path, map_location=self.device, weights_only=True)
            if isinstance(state, dict) and "model_state_dict" in state:
                state = state["model_state_dict"]
            self.model.load_state_dict(state)
            self.weights_loaded = True
            logger.info("Loaded trained weights from %s", config.weights_path)
        else:
            self.weights_loaded = False
            logger.warning(
                "Trained weights not found at %s; running with ImageNet-initialized backbone.",
                config.weights_path,
            )

        self.model.eval()

    @torch.inference_mode()
    def extract_embedding(self, preprocessed_2d: np.ndarray) -> np.ndarray:
        tensor = prepare_image_tensor(preprocessed_2d).to(self.device)
        emb = self.model(tensor).squeeze(0).cpu().numpy()
        return l2_normalize(emb)
