from __future__ import annotations

import json
import re
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .config import (
    ALLOWED_CATEGORIES,
    DEFAULT_CONFIG_PATH,
    DEFAULT_DB_PATH,
    DEFAULT_UPLOAD_ROOT,
    MAX_UPLOAD_BYTES,
    UPLOAD_CHUNK_BYTES,
    ModelConfig,
    ensure_storage_dirs,
    load_model_config,
)
from .database import blob_to_embedding, embedding_to_blob, get_connection, init_db
from .model import (
    SignatureInferenceEngine,
    classify_decision,
    compute_mean_embedding,
    cosine_distance,
    distance_to_score,
)
from .preprocessing import (
    ALLOWED_MIME_TYPES,
    InvalidImageError,
    NoInkDetectedError,
    detect_image_format,
    encode_png_lossless,
    preprocess_signature,
)

SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_-]+\.(jpg|jpeg|png)$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _rel_path_to_url(rel_path: str) -> str:
    # Stored relative path format: "<category>/<filename>"
    parts = rel_path.replace("\\", "/").split("/")
    if len(parts) != 2:
        raise ValueError(f"Invalid stored relative path: {rel_path}")
    return f"/files/{parts[0]}/{parts[1]}"


def _unlink_files(upload_root: Path, rel_paths: list[str]) -> None:
    for rel in rel_paths:
        if not rel:
            continue
        target = (upload_root / rel).resolve()
        # Guard against ever deleting outside upload_root.
        if upload_root.resolve() in target.parents:
            target.unlink(missing_ok=True)


async def _read_upload_checked(upload: UploadFile) -> tuple[bytes, str]:
    content_type = (upload.content_type or "").lower().split(";")[0].strip()
    if content_type and content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Tipe file tidak didukung ({content_type}). Hanya JPEG dan PNG yang diizinkan.",
        )

    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(UPLOAD_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Ukuran file melebihi batas maksimal 5 MB.",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    fmt = detect_image_format(data)
    if fmt is None:
        raise HTTPException(
            status_code=415,
            detail="Format file tidak valid (magic bytes bukan JPEG atau PNG).",
        )
    return data, fmt


def _select_reference_urls(conn, owner_id: int, mean_embedding) -> tuple[str | None, list[str]]:
    rows = conn.execute(
        "SELECT raw_image_path, embedding FROM signature_samples WHERE owner_id = ? ORDER BY id ASC",
        (owner_id,),
    ).fetchall()
    if not rows:
        return None, []

    best_url: str | None = None
    best_dist = float("inf")
    all_urls: list[str] = []
    for row in rows:
        url = _rel_path_to_url(row["raw_image_path"])
        all_urls.append(url)
        emb = blob_to_embedding(row["embedding"])
        dist = cosine_distance(emb, mean_embedding)
        if dist < best_dist:
            best_dist = dist
            best_url = url
    return best_url, all_urls


def _build_stages_urls(
    test_image_path: str,
    preprocessed_image_path: str,
    stage_images_json: str | None,
) -> dict[str, str] | None:
    if not stage_images_json:
        return None
    stage_paths = json.loads(stage_images_json)
    return {
        "original": _rel_path_to_url(test_image_path),
        "grayscale": _rel_path_to_url(stage_paths["grayscale"]),
        "thresholded": _rel_path_to_url(stage_paths["thresholded"]),
        "autocrop_pad": _rel_path_to_url(preprocessed_image_path),
    }


def create_app(
    db_path: Path = DEFAULT_DB_PATH,
    upload_root: Path = DEFAULT_UPLOAD_ROOT,
    config_path: Path = DEFAULT_CONFIG_PATH,
    engine: SignatureInferenceEngine | None = None,
) -> FastAPI:
    state: dict[str, Any] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ensure_storage_dirs(upload_root)
        init_db(db_path)
        cfg: ModelConfig = load_model_config(config_path)
        state["config"] = cfg
        state["engine"] = engine if engine is not None else SignatureInferenceEngine(cfg)
        yield
        state.clear()

    app = FastAPI(
        title="Signature Verification API",
        version="1.2.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        cfg: ModelConfig = state["config"]
        eng = state["engine"]
        return {
            "status": "ok",
            "model_loaded": eng is not None,
            "weights_loaded": getattr(eng, "weights_loaded", False),
            "model_version": cfg.model_version,
            "mode_input": cfg.mode_input,
        }

    @app.post("/owners/register", status_code=201)
    async def register_owner(
        name: str = Form(...),
        files: list[UploadFile] = File(...),
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not (2 <= len(clean_name) <= 100):
            raise HTTPException(
                status_code=400,
                detail="Nama pemilik harus berisi 2 hingga 100 karakter setelah trim spasi.",
            )
        if not (3 <= len(files) <= 5):
            raise HTTPException(
                status_code=400,
                detail="Registrasi membutuhkan 3 hingga 5 foto sampel tanda tangan.",
            )

        cfg: ModelConfig = state["config"]
        eng = state["engine"]

        # Phase A: Validate, preprocess, and extract embeddings entirely in memory first.
        prepared_samples: list[dict[str, Any]] = []
        failed_samples: list[dict[str, Any]] = []

        for idx, upload in enumerate(files):
            raw_bytes, _fmt = await _read_upload_checked(upload)
            try:
                proc = preprocess_signature(
                    raw_bytes,
                    mode_input=cfg.mode_input,
                    min_area_ratio=cfg.min_area_ratio,
                    target_size=cfg.input_size,
                )
                emb = eng.extract_embedding(proc.autocrop_pad)
                prepared_samples.append(
                    {
                        "raw_bytes": proc.original_jpeg_bytes,
                        "preprocessed_bytes": encode_png_lossless(proc.autocrop_pad),
                        "embedding": emb,
                    }
                )
            except (NoInkDetectedError, InvalidImageError) as exc:
                failed_samples.append({"index": idx, "reason": str(exc)})

        if failed_samples:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "Sebagian sampel gagal diproses. Tidak ada data yang disimpan (all-or-nothing).",
                    "failed_samples": failed_samples,
                },
            )

        mean_emb = compute_mean_embedding([s["embedding"] for s in prepared_samples])
        now = _utc_now_iso()

        # Phase B: Write permanent files, then insert into SQLite with file rollback on error.
        written_rel_paths: list[str] = []
        sample_records: list[tuple[str, str, bytes]] = []
        try:
            for sample in prepared_samples:
                uid = uuid.uuid4().hex
                raw_rel = f"samples/{uid}.jpg"
                prep_rel = f"preprocessed/{uid}.png"
                (upload_root / raw_rel).write_bytes(sample["raw_bytes"])
                written_rel_paths.append(raw_rel)
                (upload_root / prep_rel).write_bytes(sample["preprocessed_bytes"])
                written_rel_paths.append(prep_rel)
                sample_records.append((raw_rel, prep_rel, embedding_to_blob(sample["embedding"])))

            with get_connection(db_path) as conn:
                cur = conn.execute(
                    "INSERT INTO owners (name, mean_embedding, created_at) VALUES (?, ?, ?)",
                    (clean_name, embedding_to_blob(mean_emb), now),
                )
                owner_id = int(cur.lastrowid)
                conn.executemany(
                    """
                    INSERT INTO signature_samples
                        (owner_id, raw_image_path, preprocessed_image_path, embedding, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (owner_id, raw_rel, prep_rel, emb_blob, now)
                        for raw_rel, prep_rel, emb_blob in sample_records
                    ],
                )
                conn.commit()
        except Exception:
            _unlink_files(upload_root, written_rel_paths)
            raise

        return {
            "owner_id": owner_id,
            "name": clean_name,
            "sample_count": len(sample_records),
            "created_at": now,
        }

    @app.get("/owners")
    def list_owners() -> list[dict[str, Any]]:
        with get_connection(db_path) as conn:
            rows = conn.execute(
                """
                SELECT o.id, o.name, o.created_at, COUNT(s.id) AS sample_count
                FROM owners o
                LEFT JOIN signature_samples s ON s.owner_id = o.id
                GROUP BY o.id
                ORDER BY o.created_at DESC, o.id DESC
                """
            ).fetchall()
        return [
            {
                "owner_id": row["id"],
                "name": row["name"],
                "sample_count": row["sample_count"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    @app.delete("/owners/{owner_id}")
    def delete_owner(owner_id: int) -> dict[str, Any]:
        files_to_delete: list[str] = []
        with get_connection(db_path) as conn:
            exists = conn.execute("SELECT id FROM owners WHERE id = ?", (owner_id,)).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail="Pemilik tidak ditemukan.")

            # Step 1: Collect all related file paths before deletion.
            for row in conn.execute(
                "SELECT raw_image_path, preprocessed_image_path FROM signature_samples WHERE owner_id = ?",
                (owner_id,),
            ).fetchall():
                files_to_delete.extend([row["raw_image_path"], row["preprocessed_image_path"]])

            for row in conn.execute(
                "SELECT test_image_path, preprocessed_image_path, stage_images_json FROM verification_history WHERE owner_id = ?",
                (owner_id,),
            ).fetchall():
                files_to_delete.extend([row["test_image_path"], row["preprocessed_image_path"]])
                if row["stage_images_json"]:
                    stages = json.loads(row["stage_images_json"])
                    files_to_delete.extend([stages.get("grayscale", ""), stages.get("thresholded", "")])

            # Step 2: Delete DB row (ON DELETE CASCADE removes samples & history) and commit.
            conn.execute("DELETE FROM owners WHERE id = ?", (owner_id,))
            conn.commit()

        # Step 3: Remove physical files only after DB commit succeeds.
        _unlink_files(upload_root, files_to_delete)
        return {"deleted": True, "owner_id": owner_id}

    @app.post("/verify")
    async def verify_signature(
        owner_id: int = Form(...),
        file: UploadFile = File(...),
        include_stages: bool = Form(False),
    ) -> dict[str, Any]:
        raw_bytes, _fmt = await _read_upload_checked(file)

        with get_connection(db_path) as conn:
            owner = conn.execute(
                "SELECT id, name, mean_embedding FROM owners WHERE id = ?",
                (owner_id,),
            ).fetchone()
            if owner is None:
                raise HTTPException(status_code=404, detail="Pemilik referensi tidak ditemukan.")
            mean_emb = blob_to_embedding(owner["mean_embedding"])
            ref_url, ref_urls = _select_reference_urls(conn, owner_id, mean_emb)

        cfg: ModelConfig = state["config"]
        eng = state["engine"]

        try:
            proc = preprocess_signature(
                raw_bytes,
                mode_input=cfg.mode_input,
                min_area_ratio=cfg.min_area_ratio,
                target_size=cfg.input_size,
            )
        except (NoInkDetectedError, InvalidImageError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        test_emb = eng.extract_embedding(proc.autocrop_pad)
        dist = cosine_distance(test_emb, mean_emb)
        score = round(distance_to_score(dist), 2)
        dist_rounded = round(dist, 6)
        decision = classify_decision(score, cfg.t_bawah, cfg.t_atas)
        thresholds = cfg.thresholds_dict
        now = _utc_now_iso()

        uid = uuid.uuid4().hex
        test_rel = f"verifications/{uid}.jpg"
        prep_rel = f"preprocessed/{uid}.png"
        stage_json: str | None = None
        written_rel_paths: list[str] = []

        try:
            (upload_root / test_rel).write_bytes(proc.original_jpeg_bytes)
            written_rel_paths.append(test_rel)
            (upload_root / prep_rel).write_bytes(encode_png_lossless(proc.autocrop_pad))
            written_rel_paths.append(prep_rel)

            if include_stages:
                # Only save the 2 intermediate stages; original & autocrop_pad reuse primary paths.
                gray_rel = f"stages/{uid}_gray.png"
                thresh_rel = f"stages/{uid}_thresh.png"
                (upload_root / gray_rel).write_bytes(encode_png_lossless(proc.grayscale))
                written_rel_paths.append(gray_rel)
                (upload_root / thresh_rel).write_bytes(encode_png_lossless(proc.thresholded))
                written_rel_paths.append(thresh_rel)
                stage_json = json.dumps({"grayscale": gray_rel, "thresholded": thresh_rel})

            with get_connection(db_path) as conn:
                cur = conn.execute(
                    """
                    INSERT INTO verification_history
                        (owner_id, test_image_path, preprocessed_image_path, stage_images_json,
                         similarity_score, distance, decision, thresholds_json, model_version, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        owner_id,
                        test_rel,
                        prep_rel,
                        stage_json,
                        score,
                        dist_rounded,
                        decision,
                        json.dumps(thresholds),
                        cfg.model_version,
                        now,
                    ),
                )
                history_id = int(cur.lastrowid)
                conn.commit()
        except Exception:
            _unlink_files(upload_root, written_rel_paths)
            raise

        return {
            "history_id": history_id,
            "owner_id": owner_id,
            "owner_name": owner["name"],
            "similarity_score": score,
            "distance": dist_rounded,
            "decision": decision,
            "thresholds": thresholds,
            "model_version": cfg.model_version,
            "test_image_url": _rel_path_to_url(test_rel),
            "preprocessed_image_url": _rel_path_to_url(prep_rel),
            "reference_image_url": ref_url,
            "reference_image_urls": ref_urls,
            "stages": _build_stages_urls(test_rel, prep_rel, stage_json),
            "created_at": now,
        }

    @app.get("/history")
    def list_history(
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ) -> dict[str, Any]:
        with get_connection(db_path) as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM verification_history").fetchone()[0])
            rows = conn.execute(
                """
                SELECT h.id, h.owner_id, o.name AS owner_name, h.similarity_score,
                       h.decision, h.test_image_path, h.created_at
                FROM verification_history h
                JOIN owners o ON o.id = h.owner_id
                ORDER BY h.created_at DESC, h.id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "history_id": row["id"],
                    "owner_id": row["owner_id"],
                    "owner_name": row["owner_name"],
                    "similarity_score": row["similarity_score"],
                    "decision": row["decision"],
                    "thumbnail_url": _rel_path_to_url(row["test_image_path"]),
                    "created_at": row["created_at"],
                }
                for row in rows
            ],
        }

    @app.get("/history/{history_id}")
    def get_history_detail(history_id: int) -> dict[str, Any]:
        with get_connection(db_path) as conn:
            row = conn.execute(
                """
                SELECT h.*, o.name AS owner_name, o.mean_embedding
                FROM verification_history h
                JOIN owners o ON o.id = h.owner_id
                WHERE h.id = ?
                """,
                (history_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Riwayat verifikasi tidak ditemukan.")

            mean_emb = blob_to_embedding(row["mean_embedding"])
            ref_url, ref_urls = _select_reference_urls(conn, row["owner_id"], mean_emb)

        return {
            "history_id": row["id"],
            "owner_id": row["owner_id"],
            "owner_name": row["owner_name"],
            "test_image_url": _rel_path_to_url(row["test_image_path"]),
            "reference_image_url": ref_url,
            "reference_image_urls": ref_urls,
            "preprocessed_image_url": _rel_path_to_url(row["preprocessed_image_path"]),
            "similarity_score": row["similarity_score"],
            "distance": row["distance"],
            "decision": row["decision"],
            "thresholds": json.loads(row["thresholds_json"]),
            "model_version": row["model_version"],
            "stages": _build_stages_urls(
                row["test_image_path"],
                row["preprocessed_image_path"],
                row["stage_images_json"],
            ),
            "created_at": row["created_at"],
        }

    @app.delete("/history/{history_id}")
    def delete_history(history_id: int) -> dict[str, Any]:
        files_to_delete: list[str] = []
        with get_connection(db_path) as conn:
            row = conn.execute(
                "SELECT test_image_path, preprocessed_image_path, stage_images_json FROM verification_history WHERE id = ?",
                (history_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Riwayat verifikasi tidak ditemukan.")

            # Step 1: Collect file paths belonging to this history entry.
            files_to_delete.extend([row["test_image_path"], row["preprocessed_image_path"]])
            if row["stage_images_json"]:
                stages = json.loads(row["stage_images_json"])
                files_to_delete.extend([stages.get("grayscale", ""), stages.get("thresholded", "")])

            # Step 2: Delete DB row and commit.
            conn.execute("DELETE FROM verification_history WHERE id = ?", (history_id,))
            conn.commit()

        # Step 3: Remove physical files after commit succeeds.
        _unlink_files(upload_root, files_to_delete)
        return {"deleted": True, "history_id": history_id}

    @app.get("/files/{category}/{filename}")
    def serve_file(category: str, filename: str) -> FileResponse:
        if category not in ALLOWED_CATEGORIES:
            raise HTTPException(status_code=400, detail="Kategori file tidak valid.")
        if not SAFE_FILENAME_RE.match(filename):
            raise HTTPException(status_code=400, detail="Nama file tidak valid.")

        target = (upload_root / category / filename).resolve()
        expected_parent = (upload_root / category).resolve()
        if target.parent != expected_parent or not target.is_file():
            raise HTTPException(status_code=404, detail="File tidak ditemukan.")

        media_type = "image/png" if target.suffix.lower() == ".png" else "image/jpeg"
        return FileResponse(path=target, media_type=media_type)

    return app


app = create_app()
