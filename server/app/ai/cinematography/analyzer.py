from __future__ import annotations

import hashlib
import json
import math
import re

import cv2
import numpy as np

from app.ai.preprocessing.image import load_image
from app.schemas.analysis import (
    CameraMovement,
    Cinematography,
    Framing,
    Observations,
    PanelAnalysis,
    Point,
    Recommendation,
    Transition,
    Uncertainty,
)
from app.utils import clamp

SHOT_SCALE_ORDER = [
    "extreme_wide_shot",
    "wide_shot",
    "full_shot",
    "medium_long_shot",
    "medium_shot",
    "medium_close_up",
    "close_up",
    "extreme_close_up",
    "insert_shot",
]

PACING_RANGES = {
    "fast_action": (0.8, 2.5),
    "cinematic": (2.0, 5.0),
    "dramatic": (4.0, 8.0),
    "documentary": (3.0, 7.0),
    "artistic_slow": (5.0, 12.0),
}

SHOT_DURATION_WEIGHT = {
    "extreme_wide_shot": 0.95,
    "wide_shot": 0.82,
    "full_shot": 0.72,
    "medium_long_shot": 0.65,
    "medium_shot": 0.56,
    "medium_close_up": 0.50,
    "close_up": 0.44,
    "extreme_close_up": 0.40,
    "insert_shot": 0.38,
}


def _focus_point(gray: np.ndarray) -> tuple[Point, float]:
    sobel_x = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    sobel_y = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    magnitude = cv2.magnitude(sobel_x, sobel_y)
    blurred = cv2.GaussianBlur(magnitude, (0, 0), 9)
    blurred = blurred / (blurred.max() + 1e-6)
    height, width = blurred.shape
    ys = np.linspace(0, 1, height)[:, None]
    xs = np.linspace(0, 1, width)[None, :]
    center_weight = 0.65 + 0.35 * np.exp(-(((xs - 0.5) / 0.42) ** 2 + ((ys - 0.5) / 0.42) ** 2))
    weights = blurred**1.6 * center_weight
    total = float(weights.sum()) + 1e-6
    focus_x = float((weights * xs).sum() / total)
    focus_y = float((weights * ys).sum() / total)
    peak = float(blurred.max())
    return Point(x=round(clamp(focus_x), 4), y=round(clamp(focus_y), 4)), peak


def _subject_bbox(gray: np.ndarray) -> tuple[float, tuple[int, int, int, int] | None]:
    height, width = gray.shape
    page_area = height * width
    ink = (gray < np.percentile(gray, 32)).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel, iterations=2)
    contours, _ = cv2.findContours(ink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    best: tuple[float, tuple[int, int, int, int]] | None = None
    best_score = 0.0
    for contour in contours:
        area = cv2.contourArea(contour)
        if area < page_area * 0.0004:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        bbox_ratio = (w * h) / page_area
        cx, cy = x + w / 2, y + h / 2
        centrality = 1.0 - math.hypot((cx / width) - 0.5, (cy / height) - 0.5)
        score = bbox_ratio * (0.55 + 0.45 * max(0.0, centrality))
        if score > best_score:
            best_score = score
            best = (bbox_ratio, (x, y, w, h))
    return (best[0], best[1]) if best else (0.0, None)


def _face_ratio(gray: np.ndarray) -> float:
    try:
        cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        )
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(32, 32))
    except Exception:  # noqa: BLE001
        return 0.0
    if len(faces) == 0:
        return 0.0
    height, width = gray.shape
    largest = max(faces, key=lambda face: face[2] * face[3])
    return float((largest[2] * largest[3]) / (width * height))


def classify_shot_size(subject_ratio: float, face_ratio: float) -> str:
    if face_ratio >= 0.18:
        return "extreme_close_up"
    if face_ratio >= 0.09:
        return "close_up"
    if face_ratio >= 0.05:
        return "medium_close_up"
    if face_ratio >= 0.025:
        return "medium_shot"
    if subject_ratio >= 0.58:
        return "extreme_close_up"
    if subject_ratio >= 0.42:
        return "close_up"
    if subject_ratio >= 0.28:
        return "medium_close_up"
    if subject_ratio >= 0.17:
        return "medium_shot"
    if subject_ratio >= 0.10:
        return "medium_long_shot"
    if subject_ratio >= 0.055:
        return "full_shot"
    if subject_ratio >= 0.022:
        return "wide_shot"
    return "extreme_wide_shot"


def _camera_angle(focus: Point, skew_angle: float) -> str:
    if abs(skew_angle) > 8:
        return "dutch_angle"
    if focus.y < 0.34:
        return "low_angle"
    if focus.y > 0.68:
        return "high_angle"
    return "eye_level"


def _composition_tags(shot_size: str, focus: Point) -> list[str]:
    tags: list[str] = []
    if shot_size in {"extreme_wide_shot", "wide_shot"}:
        tags.append("establishing_shot")
    if abs(focus.x - 0.5) < 0.075 and abs(focus.y - 0.5) < 0.075:
        tags.append("centered")
    thirds = (1 / 3, 2 / 3)
    if any(abs(focus.x - t) < 0.06 for t in thirds) and any(abs(focus.y - t) < 0.08 for t in thirds):
        tags.append("rule_of_thirds")
    return tags


def _narrative_purpose(shot_size: str, order: int, total: int) -> str:
    if order == 0:
        return "establish_scene"
    if total and order == total - 1:
        return "resolution"
    if shot_size in {"extreme_close_up", "close_up"}:
        return "show_reaction"
    if shot_size == "insert_shot":
        return "reveal_detail"
    if shot_size in {"wide_shot", "extreme_wide_shot"}:
        return "establish_scene"
    return "deliver_dialogue"


def _movement_for(
    shot_size: str, focus: Point, complexity: float, order: int
) -> CameraMovement:
    offset_x = focus.x - 0.5
    offset_y = focus.y - 0.5
    start = Framing(x=0.5, y=0.5, scale=1.0)
    if shot_size in {"extreme_wide_shot", "wide_shot", "full_shot"}:
        if abs(offset_x) > 0.12:
            movement = "pan_left" if offset_x > 0 else "pan_right"
            end = Framing(x=clamp(0.5 + offset_x * 0.35), y=0.5, scale=1.06)
            return CameraMovement(type=movement, intensity=0.18, easing="ease_in_out", start=start, end=end)
        if complexity > 0.12:
            return CameraMovement(
                type="zoom_in", intensity=0.08, easing="ease_in_out", start=start,
                end=Framing(x=clamp(focus.x), y=clamp(focus.y), scale=1.06),
            )
        return CameraMovement(type="static", intensity=0.0, start=start, end=start)
    if shot_size in {"close_up", "extreme_close_up"}:
        return CameraMovement(
            type="zoom_in",
            intensity=0.12,
            easing="ease_in_out",
            start=start,
            end=Framing(x=clamp(focus.x), y=clamp(focus.y), scale=1.10),
        )
    if shot_size == "insert_shot":
        return CameraMovement(type="static", intensity=0.0, start=start, end=start)
    if complexity > 0.16:
        return CameraMovement(
            type="dolly_in",
            intensity=0.12,
            easing="ease_in_out",
            start=start,
            end=Framing(x=clamp(focus.x), y=clamp(focus.y), scale=1.09),
        )
    if abs(offset_y) > 0.14:
        movement = "tilt_down" if offset_y > 0 else "tilt_up"
        return CameraMovement(
            type=movement,
            intensity=0.1,
            easing="ease_in_out",
            start=start,
            end=Framing(x=0.5, y=clamp(0.5 + offset_y * 0.2), scale=1.04),
        )
    return CameraMovement(type="static", intensity=0.0, start=start, end=start)


def estimate_duration(
    *,
    shot_size: str,
    complexity: float,
    pacing: str,
    explicit_seconds: float | None = None,
    target_duration_seconds: float | None = None,
    panel_count: int = 1,
) -> float:
    if explicit_seconds is not None:
        return float(clamp(explicit_seconds, 0.5, 20.0))
    low, high = PACING_RANGES.get(pacing, PACING_RANGES["cinematic"])
    weight = SHOT_DURATION_WEIGHT.get(shot_size, 0.6)
    base = low + (high - low) * weight
    base *= 1.0 + min(0.25, complexity * 0.8)
    if target_duration_seconds and panel_count > 0:
        scaled = target_duration_seconds / panel_count
        base = base * 0.35 + scaled * 0.65
    return round(float(clamp(base, 0.5, 20.0)), 2)


DURATION_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:s|sec|secs|second|seconds)\b", re.IGNORECASE)


def parse_duration_annotation(annotations: list[str]) -> float | None:
    for text in annotations:
        match = DURATION_PATTERN.search(text or "")
        if match:
            value = float(match.group(1))
            if 0.5 <= value <= 20:
                return value
    return None


def analyze_image(
    data: bytes,
    *,
    panel_id: str,
    pacing: str = "cinematic",
    order: int = 0,
    total: int = 1,
    annotations: list[str] | None = None,
    target_duration_seconds: float | None = None,
) -> PanelAnalysis:
    loaded = load_image(data)
    bgr = loaded.bgr
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    focus, peak = _focus_point(gray)
    subject_ratio, bbox = _subject_bbox(gray)
    face_ratio = _face_ratio(gray)
    shot_size = classify_shot_size(subject_ratio, face_ratio)
    edges = cv2.Canny(gray, 60, 160)
    complexity = float(np.count_nonzero(edges) / edges.size)
    skew = 0.0
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, 60, minLineLength=max(30, gray.shape[1] // 6), maxLineGap=12)
    if lines is not None:
        angles = []
        for line in lines[:60]:
            coords = np.asarray(line).reshape(-1)
            if coords.size < 4:
                continue
            x1, y1, x2, y2 = (int(value) for value in coords[:4])
            angle = math.degrees(math.atan2(y2 - y1, x2 - x1))
            if -35 < angle < 35:
                angles.append(angle)
        if angles:
            skew = float(np.median(angles))
    angle = _camera_angle(focus, skew)
    tags = _composition_tags(shot_size, focus)
    narrative = _narrative_purpose(shot_size, order, total)
    movement = _movement_for(shot_size, focus, complexity, order)
    explicit = parse_duration_annotation(annotations or [])
    duration = estimate_duration(
        shot_size=shot_size,
        complexity=complexity,
        pacing=pacing,
        explicit_seconds=explicit,
        target_duration_seconds=target_duration_seconds,
        panel_count=total,
    )
    subjects: list[str] = []
    if face_ratio > 0.02:
        subjects.append("character")
    if subject_ratio > 0.02:
        subjects.append("main subject")
    if not subjects:
        subjects.append("scene")
    description = f"{shot_size.replace('_', ' ')} with focal point at {focus.x:.2f}, {focus.y:.2f}"
    uncertainty_level = "medium"
    reason = "Rule-based visual estimate; camera movement is a suggestion."
    if explicit is not None:
        uncertainty_level = "low"
        reason = "Duration annotation detected in the storyboard."
    if subject_ratio < 0.012:
        uncertainty_level = "high"
        reason = "Subject scale is ambiguous; a static or subtle move is recommended."
    return PanelAnalysis(
        panel_id=panel_id,
        observations=Observations(
            description=description,
            subjects=subjects,
            visible_action=None,
            visual_focus=focus,
            annotations=annotations or [],
        ),
        cinematography=Cinematography(
            shot_size=shot_size,
            camera_angle=angle,
            composition_tags=tags,
            narrative_purpose=narrative,
        ),
        recommendation=Recommendation(
            duration_seconds=duration,
            camera_movement=movement,
            transition=Transition(type="cut", duration_seconds=0),
        ),
        uncertainty=Uncertainty(level=uncertainty_level, requires_review=True, reason=reason),
        provider="rule_based",
        model_id="kineframe-cv-v1",
        prompt_version="cinematic-v1",
        semantic_confidence=round(clamp(0.42 + complexity * 1.4, 0.2, 0.82), 3),
    )


def sequence_similarity(data_a: bytes, data_b: bytes) -> float:
    a = load_image(data_a).bgr
    b = load_image(data_b).bgr
    a = cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2GRAY), (128, 72))
    b = cv2.resize(cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), (128, 72))
    hist_a = cv2.calcHist([a], [0], None, [64], [0, 256])
    hist_b = cv2.calcHist([b], [0], None, [64], [0, 256])
    cv2.normalize(hist_a, hist_a)
    cv2.normalize(hist_b, hist_b)
    return float(max(0.0, cv2.compareHist(hist_a, hist_b, cv2.HISTCMP_CORREL)))


def cache_key_for(data: bytes, provider: str, model_id: str, prompt_version: str, config: dict) -> str:
    digest = hashlib.sha256(data).hexdigest()
    payload = json.dumps(
        {"provider": provider, "model": model_id, "prompt": prompt_version, "config": config},
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(f"{digest}:{payload}".encode()).hexdigest()
