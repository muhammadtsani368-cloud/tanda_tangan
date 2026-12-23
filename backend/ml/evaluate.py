from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score, roc_curve

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import load_model_config
from app.model import SignatureInferenceEngine, compute_mean_embedding, cosine_distance, distance_to_score
from app.preprocessing import NoInkDetectedError, preprocess_signature, resize_pad_only
from ml.train import discover_writers


def run_evaluation(
    engine: SignatureInferenceEngine,
    dataset_dir: Path,
    mode: str,
    ref_count: int = 4,
) -> dict[str, float]:
    """
    mode:
      - 'no_preprocessing': resize_pad_only baseline (same trained model)
      - 'binary': OpenCV binary preprocessing
      - 'grayscale_bg_removed': OpenCV grayscale + background removal
    """
    writers = discover_writers(dataset_dir)
    if not writers:
        raise RuntimeError(f"Tidak ada writer valid di {dataset_dir}")

    cfg = engine.config
    y_true: list[int] = []
    scores: list[float] = []

    def _extract(path: Path) -> np.ndarray | None:
        raw = path.read_bytes()
        try:
            if mode == "no_preprocessing":
                img = resize_pad_only(raw, target_size=cfg.input_size)
            else:
                img = preprocess_signature(
                    raw,
                    mode_input=mode,
                    min_area_ratio=cfg.min_area_ratio,
                    target_size=cfg.input_size,
                ).autocrop_pad
            return engine.extract_embedding(img)
        except NoInkDetectedError:
            return None

    for wid, data in writers.items():
        g_paths = data["genuine"]
        f_paths = data["forged"]
        refs = g_paths[: min(ref_count, len(g_paths) - 1)]
        test_g = g_paths[len(refs) :]

        ref_embs = [e for p in refs if (e := _extract(p)) is not None]
        if not ref_embs:
            continue
        mean_emb = compute_mean_embedding(ref_embs)

        for label, paths in [(1, test_g), (0, f_paths)]:
            for p in paths:
                emb = _extract(p)
                if emb is None:
                    continue
                d = cosine_distance(emb, mean_emb)
                y_true.append(label)
                scores.append(distance_to_score(d))

    fpr, tpr, thresholds = roc_curve(y_true, scores, pos_label=1)
    fnr = 1.0 - tpr
    eer_idx = int(np.nanargmin(np.abs(fnr - fpr)))
    eer = float((fpr[eer_idx] + fnr[eer_idx]) / 2.0) * 100.0
    auc = float(roc_auc_score(y_true, scores))

    return {
        "far": float(fpr[eer_idx]) * 100.0,
        "frr": float(fnr[eer_idx]) * 100.0,
        "eer": eer,
        "roc_auc": auc,
        "n_samples": len(y_true),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate signature model and generate ablation table.")
    parser.add_argument("--dataset-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=BACKEND_DIR / "model_config.json")
    parser.add_argument("--ref-count", type=int, default=4)
    parser.add_argument("--ablation", action="store_true", help="Run 3-mode ablation comparison table.")
    args = parser.parse_args()

    cfg = load_model_config(args.config)
    engine = SignatureInferenceEngine(cfg)

    if not args.ablation:
        res = run_evaluation(engine, args.dataset_dir, mode=cfg.mode_input, ref_count=args.ref_count)
        print(
            f"Mode={cfg.mode_input} | N={res['n_samples']} | "
            f"FAR={res['far']:.2f}% | FRR={res['frr']:.2f}% | EER={res['eer']:.2f}% | AUC={res['roc_auc']:.4f}"
        )
        return

    modes = [
        ("Tanpa Preprocessing OpenCV (Resize/Pad langsung)", "no_preprocessing"),
        ("Dengan Preprocessing OpenCV — Biner Murni", "binary"),
        ("Dengan Preprocessing OpenCV — Grayscale + Background Removal", "grayscale_bg_removed"),
    ]
    print("| Skenario Pengujian | N | FAR (%) | FRR (%) | EER (%) | ROC-AUC |")
    print("| :--- | :---: | :---: | :---: | :---: | :---: |")
    for label, mode in modes:
        res = run_evaluation(engine, args.dataset_dir, mode=mode, ref_count=args.ref_count)
        print(
            f"| {label} | {res['n_samples']} | {res['far']:.2f} | {res['frr']:.2f} | "
            f"{res['eer']:.2f} | {res['roc_auc']:.4f} |"
        )


if __name__ == "__main__":
    main()
