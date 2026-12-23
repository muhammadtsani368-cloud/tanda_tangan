from __future__ import annotations

import io
import json
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import ModelConfig
from app.database import blob_to_embedding, embedding_to_blob, get_connection, init_db
from app.main import create_app
from app.model import (
    classify_decision,
    compute_mean_embedding,
    cosine_distance,
    distance_to_score,
    l2_normalize,
    score_to_distance,
)
from app.preprocessing import NoInkDetectedError, preprocess_signature


class DummyEngine:
    """Deterministic lightweight engine for fast unit/API tests without downloading ImageNet weights."""

    weights_loaded = True

    def __init__(self, dim: int = 128) -> None:
        self.dim = dim

    def extract_embedding(self, preprocessed_2d: np.ndarray) -> np.ndarray:
        # Derive a deterministic vector from spatial block means of the preprocessed image.
        resized = cv2.resize(preprocessed_2d, (16, 8), interpolation=cv2.INTER_AREA)
        vec = 1.0 - (resized.astype(np.float32).reshape(-1) / 255.0)
        if float(np.linalg.norm(vec)) < 1e-6:
            vec[0] = 1.0
        return l2_normalize(vec[: self.dim])


def _make_signature_jpeg(seed: int = 0, width: int = 400, height: int = 200, blank: bool = False) -> bytes:
    img = Image.new("RGB", (width, height), color=(245, 245, 245))
    if not blank:
        draw = ImageDraw.Draw(img)
        pts = [
            (60 + seed * 3, 120),
            (130, 60 + seed * 2),
            (200, 140 - seed * 2),
            (290, 75 + seed * 2),
            (340, 115),
        ]
        draw.line(pts, fill=(20, 20, 20), width=6)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return buf.getvalue()


def _write_test_config(tmp_path: Path) -> Path:
    cfg_path = tmp_path / "model_config.json"
    cfg_path.write_text(
        json.dumps(
            {
                "model_version": "test-v1",
                "backbone": "resnet18",
                "embedding_dim": 128,
                "input_size": [224, 224],
                "mode_input": "grayscale_bg_removed",
                "min_area_ratio": 0.0003,
                "t_eer": 80.0,
                "t_bawah": 75.0,
                "t_atas": 85.0,
                "d_genuine_max": 0.3,
                "d_forged_min": 0.5,
                "weights_path": "weights/none.pt",
            }
        ),
        encoding="utf-8",
    )
    return cfg_path


@pytest.fixture()
def client_and_dirs(tmp_path: Path):
    db_path = tmp_path / "test.db"
    upload_root = tmp_path / "uploads"
    cfg_path = _write_test_config(tmp_path)
    app = create_app(
        db_path=db_path,
        upload_root=upload_root,
        config_path=cfg_path,
        engine=DummyEngine(),
    )
    with TestClient(app) as client:
        yield client, db_path, upload_root


def test_preprocessing_modes_and_blank_error():
    sig_bytes = _make_signature_jpeg(seed=1)
    for mode in ("binary", "grayscale_bg_removed"):
        res = preprocess_signature(sig_bytes, mode_input=mode, target_size=(224, 224))
        assert res.autocrop_pad.shape == (224, 224)
        assert res.thresholded.ndim == 2
        assert res.grayscale.ndim == 2
        assert len(res.original_jpeg_bytes) > 0

    blank_bytes = _make_signature_jpeg(blank=True)
    with pytest.raises(NoInkDetectedError):
        preprocess_signature(blank_bytes)


def test_embedding_math_and_thresholds():
    zero_norm = l2_normalize(np.zeros(8, dtype=np.float32))
    assert np.allclose(zero_norm, 0.0)

    e1 = l2_normalize(np.array([1.0, 0.0, 0.0], dtype=np.float32))
    e2 = l2_normalize(np.array([0.0, 1.0, 0.0], dtype=np.float32))
    mean_e = compute_mean_embedding([e1, e2])
    assert abs(float(np.linalg.norm(mean_e)) - 1.0) < 1e-6

    assert abs(cosine_distance(e1, e1)) < 1e-6
    assert abs(distance_to_score(0.0) - 100.0) < 1e-6
    assert abs(distance_to_score(2.0) - 0.0) < 1e-6
    assert score_to_distance(85.0) < score_to_distance(75.0)  # d_genuine_max < d_forged_min

    assert classify_decision(90.0, 75.0, 85.0) == "GENUINE"
    assert classify_decision(80.0, 75.0, 85.0) == "UNCERTAIN"
    assert classify_decision(70.0, 75.0, 85.0) == "FORGED"


def test_sqlite_blob_roundtrip_and_pragmas(tmp_path: Path):
    db_path = tmp_path / "pragma.db"
    init_db(db_path)
    with get_connection(db_path) as conn:
        assert conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        assert conn.execute("PRAGMA journal_mode;").fetchone()[0].lower() == "wal"

    vec = np.array([0.1, -0.5, 0.85], dtype=np.float32)
    restored = blob_to_embedding(embedding_to_blob(vec))
    assert restored.dtype == np.float32
    assert np.allclose(vec, restored)


def test_full_api_flow_and_error_cases(client_and_dirs):
    client, db_path, upload_root = client_and_dirs

    # Health
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["model_version"] == "test-v1"

    # Validation errors on register: short name after trim, wrong sample count, non-image (415), >5MB (413)
    good = _make_signature_jpeg(seed=1)
    assert client.post("/owners/register", data={"name": " A "}, files=[("files", ("a.jpg", good, "image/jpeg"))] * 3).status_code == 400
    assert client.post("/owners/register", data={"name": "Budi"}, files=[("files", ("a.jpg", good, "image/jpeg"))] * 2).status_code == 400
    assert client.post("/owners/register", data={"name": "Budi"}, files=[("files", ("a.txt", b"hello", "text/plain"))] * 3).status_code == 415
    big_payload = b"\xff\xd8\xff" + b"\x00" * (5 * 1024 * 1024 + 10)
    assert client.post("/owners/register", data={"name": "Budi"}, files=[("files", ("big.jpg", big_payload, "image/jpeg"))] * 3).status_code == 413

    # All-or-nothing partial failure (index 1 is blank)
    blank = _make_signature_jpeg(blank=True)
    r_partial = client.post(
        "/owners/register",
        data={"name": "Budi"},
        files=[
            ("files", ("s0.jpg", _make_signature_jpeg(1), "image/jpeg")),
            ("files", ("s1.jpg", blank, "image/jpeg")),
            ("files", ("s2.jpg", _make_signature_jpeg(2), "image/jpeg")),
        ],
    )
    assert r_partial.status_code == 400
    assert r_partial.json()["detail"]["failed_samples"][0]["index"] == 1
    assert list((upload_root / "samples").glob("*")) == []
    assert client.get("/owners").json() == []

    # Valid registration (duplicate names allowed)
    files_ok = [
        ("files", ("s0.jpg", _make_signature_jpeg(1), "image/jpeg")),
        ("files", ("s1.jpg", _make_signature_jpeg(2), "image/jpeg")),
        ("files", ("s2.jpg", _make_signature_jpeg(3), "image/jpeg")),
    ]
    r_reg = client.post("/owners/register", data={"name": "  Budi Santoso  "}, files=files_ok)
    assert r_reg.status_code == 201
    owner_id = r_reg.json()["owner_id"]
    assert r_reg.json()["name"] == "Budi Santoso"
    assert r_reg.json()["sample_count"] == 3

    # Verify with include_stages=true
    r_ver = client.post(
        "/verify",
        data={"owner_id": str(owner_id), "include_stages": "true"},
        files={"file": ("test.jpg", _make_signature_jpeg(2), "image/jpeg")},
    )
    assert r_ver.status_code == 200
    body = r_ver.json()
    history_id = body["history_id"]
    assert body["decision"] == "GENUINE"
    assert body["model_version"] == "test-v1"
    assert body["thresholds"]["d_genuine_max"] < body["thresholds"]["d_forged_min"]
    assert body["reference_image_url"].startswith("/files/samples/")
    assert len(body["reference_image_urls"]) == 3
    assert body["stages"]["original"] == body["test_image_url"]
    assert body["stages"]["autocrop_pad"] == body["preprocessed_image_url"]
    assert len(list((upload_root / "stages").glob("*.png"))) == 2

    # File serving content-types & security
    r_jpg = client.get(body["reference_image_url"])
    assert r_jpg.status_code == 200
    assert r_jpg.headers["content-type"].startswith("image/jpeg")

    r_png = client.get(body["preprocessed_image_url"])
    assert r_png.status_code == 200
    assert r_png.headers["content-type"].startswith("image/png")

    assert client.get("/files/invalid/abc.jpg").status_code == 400
    assert client.get("/files/samples/..secret.jpg").status_code == 400

    # History list & detail
    r_hist = client.get("/history")
    assert r_hist.status_code == 200
    assert r_hist.json()["total"] == 1
    assert r_hist.json()["limit"] == 20
    assert r_hist.json()["items"][0]["thumbnail_url"] == body["test_image_url"]

    r_detail = client.get(f"/history/{history_id}")
    assert r_detail.status_code == 200
    assert r_detail.json()["stages"]["grayscale"] == body["stages"]["grayscale"]

    # Delete history removes verification & stage files but keeps owner samples
    assert client.delete(f"/history/{history_id}").status_code == 200
    assert client.get(f"/history/{history_id}").status_code == 404
    assert list((upload_root / "verifications").glob("*")) == []
    assert list((upload_root / "stages").glob("*")) == []
    assert len(list((upload_root / "samples").glob("*"))) == 3

    # Delete owner cascades and leaves zero orphan files
    assert client.delete(f"/owners/{owner_id}").status_code == 200
    assert client.delete(f"/owners/{owner_id}").status_code == 404
    for cat in ("samples", "verifications", "preprocessed", "stages"):
        assert list((upload_root / cat).glob("*")) == []
