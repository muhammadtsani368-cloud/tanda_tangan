from __future__ import annotations

import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
ALLOWED_MIME_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png"})


class InvalidImageError(ValueError):
    """Raised when image bytes are corrupted or cannot be decoded."""


class NoInkDetectedError(ValueError):
    """Raised when no signature ink pixels remain after thresholding and noise filtering."""


@dataclass
class PreprocessedResult:
    original_jpeg_bytes: bytes
    grayscale: np.ndarray        # uint8 (H, W)
    thresholded: np.ndarray      # uint8 (H, W) — ink=0, bg=255 (segmentation mask)
    autocrop_pad: np.ndarray     # uint8 (target_h, target_w) — model input on white=255 bg


def detect_image_format(data: bytes) -> str | None:
    if data.startswith(JPEG_MAGIC):
        return "jpeg"
    if data.startswith(PNG_MAGIC):
        return "png"
    return None


def encode_png_lossless(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise InvalidImageError("Gagal mengenkode citra PNG")
    return buf.tobytes()


def _resize_with_white_padding(img: np.ndarray, target_size: tuple[int, int]) -> np.ndarray:
    target_w, target_h = target_size
    h, w = img.shape[:2]
    if h == 0 or w == 0:
        raise NoInkDetectedError("Dimensi area tanda tangan tidak valid")

    scale = min(target_w / w, target_h / h)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_LINEAR
    resized = cv2.resize(img, (new_w, new_h), interpolation=interp)

    canvas = np.full((target_h, target_w), 255, dtype=np.uint8)
    y_off = (target_h - new_h) // 2
    x_off = (target_w - new_w) // 2
    canvas[y_off : y_off + new_h, x_off : x_off + new_w] = resized
    return canvas


def _load_exif_corrected_rgb(raw_bytes: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            img.load()
            return ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise InvalidImageError("File gambar rusak atau tidak dapat dibaca") from exc


def preprocess_signature(
    raw_bytes: bytes,
    mode_input: str = "grayscale_bg_removed",
    min_area_ratio: float = 0.0003,
    target_size: tuple[int, int] = (224, 224),
) -> PreprocessedResult:
    if mode_input not in {"binary", "grayscale_bg_removed"}:
        raise ValueError(f"Unsupported mode_input: {mode_input}")

    rgb_pil = _load_exif_corrected_rgb(raw_bytes)
    jpeg_buf = io.BytesIO()
    rgb_pil.save(jpeg_buf, format="JPEG", quality=90)
    original_jpeg_bytes = jpeg_buf.getvalue()

    rgb_np = np.array(rgb_pil, dtype=np.uint8)
    gray = cv2.cvtColor(rgb_np, cv2.COLOR_RGB2GRAY)
    blurred = cv2.GaussianBlur(gray, (3, 3), 0)

    # Adaptive thresholding produces black ink (0) on white paper (255).
    thresh = cv2.adaptiveThreshold(
        blurred,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        25,
        15,
    )

    # Invert temporarily (ink=255, bg=0) for connected-component filtering and findNonZero.
    ink_mask = cv2.bitwise_not(thresh)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(ink_mask, connectivity=8)

    h_img, w_img = gray.shape
    min_area = max(1, int(h_img * w_img * min_area_ratio))
    cleaned_mask = np.zeros_like(ink_mask)
    for label_id in range(1, num_labels):
        if stats[label_id, cv2.CC_STAT_AREA] >= min_area:
            cleaned_mask[labels == label_id] = 255

    coords = cv2.findNonZero(cleaned_mask)
    if coords is None:
        raise NoInkDetectedError("Tidak ditemukan piksel tinta tanda tangan setelah filter noise")

    x, y, w, h = cv2.boundingRect(coords)
    stage_thresholded = cv2.bitwise_not(cleaned_mask)  # black ink (0) on white bg (255)

    if mode_input == "binary":
        cropped = stage_thresholded[y : y + h, x : x + w]
    else:
        # Preserve grayscale ink intensity while removing background using the segmentation mask.
        bg_removed = np.where(cleaned_mask > 0, gray, 255).astype(np.uint8)
        cropped = bg_removed[y : y + h, x : x + w]

    autocrop_pad = _resize_with_white_padding(cropped, target_size)

    return PreprocessedResult(
        original_jpeg_bytes=original_jpeg_bytes,
        grayscale=gray,
        thresholded=stage_thresholded,
        autocrop_pad=autocrop_pad,
    )


def resize_pad_only(raw_bytes: bytes, target_size: tuple[int, int] = (224, 224)) -> np.ndarray:
    """Baseline without OpenCV thresholding/filtering/auto-crop for ablation experiments."""
    rgb_pil = _load_exif_corrected_rgb(raw_bytes)
    gray = cv2.cvtColor(np.array(rgb_pil, dtype=np.uint8), cv2.COLOR_RGB2GRAY)
    return _resize_with_white_padding(gray, target_size)
