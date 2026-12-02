from __future__ import annotations

import io
import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.core.config import settings
from app.core.exceptions import ValidationError

Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_AUDIO_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp4",
    "audio/aac",
    "audio/ogg",
}


@dataclass
class LoadedImage:
    bgr: np.ndarray
    width: int
    height: int
    mode: str


def validate_image_bytes(data: bytes, declared_type: str | None = None) -> str:
    if len(data) < 16:
        raise ValidationError("File is too small to be a valid image")
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    raise ValidationError("Unsupported or invalid image signature", details={"declared": declared_type})


def is_pdf(data: bytes) -> bool:
    return data.startswith(b"%PDF-")


def load_image(data: bytes) -> LoadedImage:
    validate_image_bytes(data)
    try:
        image = Image.open(io.BytesIO(data))
        image = ImageOps.exif_transpose(image)
        image.load()
    except Exception as exc:  # noqa: BLE001
        raise ValidationError("Could not decode image", details={"reason": str(exc)}) from exc
    if image.width * image.height > settings.max_image_pixels:
        raise ValidationError("Image dimensions exceed the allowed limit")
    if image.mode not in {"RGB", "L"}:
        image = image.convert("RGB")
    rgb = image.convert("RGB")
    arr = np.array(rgb)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    return LoadedImage(bgr=bgr, width=rgb.width, height=rgb.height, mode=image.mode)


def to_png_bytes(bgr: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".png", bgr)
    if not ok:
        raise ValidationError("Could not encode image")
    return encoded.tobytes()


def to_jpeg_bytes(bgr: np.ndarray, quality: int = 92) -> bytes:
    ok, encoded = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise ValidationError("Could not encode image")
    return encoded.tobytes()


def resize_max(bgr: np.ndarray, max_dim: int = 2400) -> tuple[np.ndarray, float]:
    height, width = bgr.shape[:2]
    largest = max(height, width)
    if largest <= max_dim:
        return bgr, 1.0
    scale = max_dim / largest
    resized = cv2.resize(bgr, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA)
    return resized, scale


def thumbnail_bytes(bgr: np.ndarray, max_dim: int = 480) -> tuple[bytes, int, int]:
    height, width = bgr.shape[:2]
    scale = min(1.0, max_dim / max(height, width))
    resized = cv2.resize(
        bgr, (max(1, int(width * scale)), max(1, int(height * scale))), interpolation=cv2.INTER_AREA
    )
    return to_jpeg_bytes(resized, 85), resized.shape[1], resized.shape[0]


def enhance_for_detection(bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    denoised = cv2.fastNlMeansDenoising(gray, None, 7, 7, 21)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(denoised)
    blurred = cv2.GaussianBlur(enhanced, (5, 5), 0)
    threshold = cv2.adaptiveThreshold(
        blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 9
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(threshold, cv2.MORPH_CLOSE, kernel, iterations=2)
    return enhanced, closed


def estimate_skew_angle(bgr: np.ndarray) -> float:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 100, minLineLength=gray.shape[1] // 4, maxLineGap=20)
    if lines is None:
        return 0.0
    angles: list[float] = []
    for line in lines[:80]:
        x1, y1, x2, y2 = line[0]
        angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
        if -30 < angle < 30:
            angles.append(angle)
    if not angles:
        return 0.0
    return float(np.median(angles))


def deskew(bgr: np.ndarray, max_angle: float = 15.0) -> np.ndarray:
    angle = estimate_skew_angle(bgr)
    if abs(angle) < 0.3 or abs(angle) > max_angle:
        return bgr
    height, width = bgr.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        bgr,
        matrix,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )


def order_quad(points: np.ndarray) -> np.ndarray:
    points = points.reshape(4, 2).astype("float32")
    sums = points.sum(axis=1)
    diffs = np.diff(points, axis=1).reshape(-1)
    ordered = np.zeros((4, 2), dtype="float32")
    ordered[0] = points[np.argmin(sums)]
    ordered[2] = points[np.argmax(sums)]
    ordered[1] = points[np.argmin(diffs)]
    ordered[3] = points[np.argmax(diffs)]
    return ordered


def detect_document_quad(bgr: np.ndarray) -> np.ndarray | None:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    _, threshold = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(threshold, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    page_area = bgr.shape[0] * bgr.shape[1]
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:8]:
        if cv2.contourArea(contour) < page_area * 0.4:
            continue
        peri = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * peri, True)
        if len(approx) == 4:
            return order_quad(approx)
    return None


def perspective_correct(bgr: np.ndarray, quad: np.ndarray | None = None) -> np.ndarray:
    quad = detect_document_quad(bgr) if quad is None else quad
    if quad is None:
        return bgr
    tl, tr, br, bl = quad
    width = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    height = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if width < 32 or height < 32:
        return bgr
    destination = np.array(
        [[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype="float32"
    )
    matrix = cv2.getPerspectiveTransform(quad, destination)
    return cv2.warpPerspective(bgr, matrix, (width, height))


def prepare_for_detection(data: bytes) -> tuple[LoadedImage, np.ndarray]:
    loaded = load_image(data)
    corrected = perspective_correct(loaded.bgr)
    corrected = deskew(corrected)
    resized, _ = resize_max(corrected, 2400)
    _, mask = enhance_for_detection(resized)
    return LoadedImage(resized, resized.shape[1], resized.shape[0], loaded.mode), mask


def image_quality_metrics(bgr: np.ndarray) -> dict[str, Any]:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    sharpness = float(laplacian.var())
    brightness = float(np.mean(gray))
    edges = cv2.Canny(gray, 50, 150)
    edge_density = float(np.count_nonzero(edges) / max(1, edges.size))
    return {
        "sharpness": round(sharpness, 2),
        "brightness": round(brightness, 2),
        "edge_density": round(edge_density, 4),
    }
