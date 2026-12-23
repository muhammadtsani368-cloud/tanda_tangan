from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import roc_auc_score, roc_curve
from torch.utils.data import DataLoader, Dataset

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.model import (
    SiameseEmbeddingNet,
    compute_mean_embedding,
    cosine_distance,
    distance_to_score,
    prepare_image_tensor,
    score_to_distance,
)
from app.preprocessing import NoInkDetectedError, preprocess_signature

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}
CEDAR_ORG_RE = re.compile(r"original_(\d+)_\d+", re.IGNORECASE)
CEDAR_FORG_RE = re.compile(r"forgeries_(\d+)_\d+", re.IGNORECASE)


def discover_writers(dataset_dir: Path) -> dict[str, dict[str, list[Path]]]:
    """
    Supports two layouts:
    1. CEDAR: <dataset_dir>/full_org/original_<id>_<n>.* and full_forg/forgeries_<id>_<n>.*
    2. Generic writer folders: <dataset_dir>/<writer_id>/genuine/* and forged/*
    """
    writers: dict[str, dict[str, list[Path]]] = {}

    full_org = dataset_dir / "full_org"
    full_forg = dataset_dir / "full_forg"
    if full_org.is_dir() and full_forg.is_dir():
        for p in sorted(full_org.iterdir()):
            if p.suffix.lower() in IMAGE_EXTS:
                m = CEDAR_ORG_RE.match(p.stem)
                if m:
                    writers.setdefault(m.group(1), {"genuine": [], "forged": []})["genuine"].append(p)
        for p in sorted(full_forg.iterdir()):
            if p.suffix.lower() in IMAGE_EXTS:
                m = CEDAR_FORG_RE.match(p.stem)
                if m:
                    writers.setdefault(m.group(1), {"genuine": [], "forged": []})["forged"].append(p)
    else:
        for writer_dir in sorted(d for d in dataset_dir.iterdir() if d.is_dir()):
            g_dir = writer_dir / "genuine"
            f_dir = writer_dir / "forged"
            if g_dir.is_dir() and f_dir.is_dir():
                g_files = sorted(p for p in g_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS)
                f_files = sorted(p for p in f_dir.iterdir() if p.suffix.lower() in IMAGE_EXTS)
                if g_files and f_files:
                    writers[writer_dir.name] = {"genuine": g_files, "forged": f_files}

    return {w: d for w, d in writers.items() if len(d["genuine"]) >= 4 and len(d["forged"]) >= 1}


def split_writers(
    writers: dict[str, dict[str, list[Path]]],
    seed: int = 42,
) -> tuple[list[str], list[str], list[str]]:
    ids = sorted(writers.keys())
    rng = random.Random(seed)
    rng.shuffle(ids)
    n = len(ids)
    n_train = max(1, int(round(n * 0.70)))
    n_val = max(1, int(round(n * 0.15)))
    train_ids = ids[:n_train]
    val_ids = ids[n_train : n_train + n_val]
    test_ids = ids[n_train + n_val :] or val_ids
    return train_ids, val_ids, test_ids


def _load_preprocessed_tensor(
    path: Path,
    mode_input: str,
    min_area_ratio: float,
    input_size: tuple[int, int],
    augment: bool = False,
) -> torch.Tensor:
    raw = path.read_bytes()
    proc = preprocess_signature(
        raw,
        mode_input=mode_input,
        min_area_ratio=min_area_ratio,
        target_size=input_size,
    )
    img = proc.autocrop_pad
    if augment:
        # Small random rotation/translation simulating phone camera jitter.
        import cv2

        h, w = img.shape
        angle = random.uniform(-5.0, 5.0)
        tx = random.uniform(-0.03 * w, 0.03 * w)
        ty = random.uniform(-0.03 * h, 0.03 * h)
        mat = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle, 1.0)
        mat[0, 2] += tx
        mat[1, 2] += ty
        img = cv2.warpAffine(img, mat, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=255)
    return prepare_image_tensor(img).squeeze(0)


class SignatureTripletDataset(Dataset):
    def __init__(
        self,
        writers: dict[str, dict[str, list[Path]]],
        writer_ids: list[str],
        mode_input: str,
        min_area_ratio: float,
        input_size: tuple[int, int],
        triplets_per_writer: int = 24,
        augment: bool = True,
    ) -> None:
        self.writers = writers
        self.writer_ids = writer_ids
        self.mode_input = mode_input
        self.min_area_ratio = min_area_ratio
        self.input_size = input_size
        self.triplets_per_writer = triplets_per_writer
        self.augment = augment

    def __len__(self) -> int:
        return len(self.writer_ids) * self.triplets_per_writer

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        wid = self.writer_ids[idx % len(self.writer_ids)]
        g_list = self.writers[wid]["genuine"]
        f_list = self.writers[wid]["forged"]

        anchor_p, pos_p = random.sample(g_list, 2)
        # 75% skilled forgery from same writer, 25% random forgery from another writer.
        if random.random() < 0.75 or len(self.writer_ids) == 1:
            neg_p = random.choice(f_list)
        else:
            other_wid = random.choice([w for w in self.writer_ids if w != wid])
            neg_p = random.choice(self.writers[other_wid]["genuine"])

        a = _load_preprocessed_tensor(anchor_p, self.mode_input, self.min_area_ratio, self.input_size, self.augment)
        p = _load_preprocessed_tensor(pos_p, self.mode_input, self.min_area_ratio, self.input_size, self.augment)
        n = _load_preprocessed_tensor(neg_p, self.mode_input, self.min_area_ratio, self.input_size, self.augment)
        return a, p, n


@torch.inference_mode()
def evaluate_writers_eer(
    model: SiameseEmbeddingNet,
    writers: dict[str, dict[str, list[Path]]],
    writer_ids: list[str],
    mode_input: str,
    min_area_ratio: float,
    input_size: tuple[int, int],
    device: torch.device,
    ref_count: int = 4,
) -> dict[str, float]:
    model.eval()
    y_true: list[int] = []
    scores: list[float] = []

    for wid in writer_ids:
        g_paths = writers[wid]["genuine"]
        f_paths = writers[wid]["forged"]
        refs = g_paths[: min(ref_count, len(g_paths) - 1)]
        test_g = g_paths[len(refs) :]

        ref_embs: list[np.ndarray] = []
        for p in refs:
            try:
                t = _load_preprocessed_tensor(p, mode_input, min_area_ratio, input_size, augment=False)
                ref_embs.append(model(t.unsqueeze(0).to(device)).squeeze(0).cpu().numpy())
            except NoInkDetectedError:
                continue
        if not ref_embs:
            continue
        mean_emb = compute_mean_embedding(ref_embs)

        for label, paths in [(1, test_g), (0, f_paths)]:
            for p in paths:
                try:
                    t = _load_preprocessed_tensor(p, mode_input, min_area_ratio, input_size, augment=False)
                except NoInkDetectedError:
                    continue
                emb = model(t.unsqueeze(0).to(device)).squeeze(0).cpu().numpy()
                d = cosine_distance(emb, mean_emb)
                y_true.append(label)
                scores.append(distance_to_score(d))

    fpr, tpr, thresholds = roc_curve(y_true, scores, pos_label=1)
    fnr = 1.0 - tpr
    eer_idx = int(np.nanargmin(np.abs(fnr - fpr)))
    eer = float((fpr[eer_idx] + fnr[eer_idx]) / 2.0)
    t_eer = float(np.clip(thresholds[eer_idx], 0.0, 100.0))
    auc = float(roc_auc_score(y_true, scores))

    return {
        "eer": eer * 100.0,
        "far_at_eer": float(fpr[eer_idx]) * 100.0,
        "frr_at_eer": float(fnr[eer_idx]) * 100.0,
        "roc_auc": auc,
        "t_eer": round(t_eer, 2),
        "samples_evaluated": len(y_true),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train Siamese Network for offline signature verification.")
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--backbone", choices=["resnet18", "mobilenet_v2"], default="resnet18")
    parser.add_argument("--mode-input", choices=["binary", "grayscale_bg_removed"], default="grayscale_bg_removed")
    parser.add_argument("--embedding-dim", type=int, default=128)
    parser.add_argument("--min-area-ratio", type=float, default=0.0003)
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--margin", type=float, default=0.3)
    parser.add_argument("--delta-margin", type=float, default=5.0, help="Gray-zone margin in score percentage points.")
    parser.add_argument("--model-version", type=str, default="siamese-resnet18-v1.0")
    parser.add_argument("--output-weights", type=Path, default=BACKEND_DIR / "weights" / "siamese_signature.pt")
    parser.add_argument("--output-config", type=Path, default=BACKEND_DIR / "model_config.json")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    writers = discover_writers(args.dataset_dir)
    if len(writers) < 3:
        raise RuntimeError(f"Minimal butuh 3 writer valid di {args.dataset_dir}, ditemukan {len(writers)}.")

    train_ids, val_ids, test_ids = split_writers(writers, seed=args.seed)
    print(f"Writer-disjoint split -> train: {len(train_ids)}, val: {len(val_ids)}, test: {len(test_ids)}")

    input_size = (224, 224)
    train_ds = SignatureTripletDataset(
        writers, train_ids, args.mode_input, args.min_area_ratio, input_size, augment=True
    )
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = SiameseEmbeddingNet(backbone=args.backbone, embedding_dim=args.embedding_dim, pretrained=True).to(device)
    criterion = nn.TripletMarginWithDistanceLoss(
        distance_function=lambda x, y: 1.0 - F.cosine_similarity(x, y),
        margin=args.margin,
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)

    best_eer = float("inf")
    best_metrics: dict[str, float] = {}
    args.output_weights.parent.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        for anchor, pos, neg in train_loader:
            anchor, pos, neg = anchor.to(device), pos.to(device), neg.to(device)
            optimizer.zero_grad()
            loss = criterion(model(anchor), model(pos), model(neg))
            loss.backward()
            optimizer.step()
            running_loss += float(loss.item())

        avg_loss = running_loss / max(1, len(train_loader))
        val_metrics = evaluate_writers_eer(
            model, writers, val_ids, args.mode_input, args.min_area_ratio, input_size, device
        )
        print(
            f"Epoch {epoch:02d}/{args.epochs} | loss={avg_loss:.4f} | "
            f"val_EER={val_metrics['eer']:.2f}% | val_AUC={val_metrics['roc_auc']:.4f} | t_eer={val_metrics['t_eer']}"
        )

        if val_metrics["eer"] < best_eer:
            best_eer = val_metrics["eer"]
            best_metrics = val_metrics
            torch.save({"model_state_dict": model.state_dict()}, args.output_weights)

    # Final evaluation on held-out writer-disjoint test set.
    state = torch.load(args.output_weights, map_location=device, weights_only=True)
    model.load_state_dict(state["model_state_dict"])
    test_metrics = evaluate_writers_eer(
        model, writers, test_ids, args.mode_input, args.min_area_ratio, input_size, device
    )
    print(f"Test (writer-disjoint) -> EER={test_metrics['eer']:.2f}%, AUC={test_metrics['roc_auc']:.4f}")

    t_eer = best_metrics["t_eer"]
    t_bawah = round(max(0.0, t_eer - args.delta_margin), 2)
    t_atas = round(min(100.0, t_eer + args.delta_margin), 2)

    rel_weights = args.output_weights
    try:
        rel_weights = args.output_weights.resolve().relative_to(args.output_config.resolve().parent)
    except ValueError:
        pass

    config_payload = {
        "model_version": args.model_version,
        "backbone": args.backbone,
        "embedding_dim": args.embedding_dim,
        "input_size": list(input_size),
        "mode_input": args.mode_input,
        "min_area_ratio": args.min_area_ratio,
        "t_eer": t_eer,
        "t_bawah": t_bawah,
        "t_atas": t_atas,
        "d_genuine_max": round(score_to_distance(t_atas), 6),
        "d_forged_min": round(score_to_distance(t_bawah), 6),
        "weights_path": str(rel_weights).replace("\\", "/"),
    }
    args.output_config.write_text(json.dumps(config_payload, indent=2) + "\n", encoding="utf-8")
    print(f"Saved calibrated config to {args.output_config}")


if __name__ == "__main__":
    main()
