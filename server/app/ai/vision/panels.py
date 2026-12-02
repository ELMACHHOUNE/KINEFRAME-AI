from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

from app.ai.preprocessing.image import (
    detect_document_quad,
    enhance_for_detection,
    load_image,
    perspective_correct,
    resize_max,
)
from app.utils import clamp


@dataclass
class PanelCandidate:
    x: int
    y: int
    width: int
    height: int
    confidence: float
    method: str = "contour"
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def area(self) -> int:
        return self.width * self.height

    def as_norm(self, page_width: int, page_height: int) -> dict[str, float]:
        return {
            "x": round(self.x / page_width, 5),
            "y": round(self.y / page_height, 5),
            "width": round(self.width / page_width, 5),
            "height": round(self.height / page_height, 5),
        }


def iou(a: PanelCandidate, b: PanelCandidate) -> float:
    left = max(a.x, b.x)
    top = max(a.y, b.y)
    right = min(a.x + a.width, b.x + b.width)
    bottom = min(a.y + a.height, b.y + b.height)
    intersection = max(0, right - left) * max(0, bottom - top)
    union = a.area + b.area - intersection
    return intersection / union if union else 0.0


def _rectangularity(contour: np.ndarray) -> float:
    rect = cv2.minAreaRect(contour)
    (_, _), (w, h), _ = rect
    rect_area = w * h
    return float(cv2.contourArea(contour) / rect_area) if rect_area else 0.0


def _candidate_from_contour(
    contour: np.ndarray, page_width: int, page_height: int
) -> PanelCandidate | None:
    page_area = page_width * page_height
    area = cv2.contourArea(contour)
    if area < page_area * 0.006:
        return None
    if area > page_area * 0.94:
        return None
    x, y, w, h = cv2.boundingRect(contour)
    if w < page_width * 0.05 or h < page_height * 0.05:
        return None
    aspect = w / max(1, h)
    if aspect < 0.12 or aspect > 8.0:
        return None
    rectangularity = _rectangularity(contour)
    extent = area / max(1, w * h)
    if rectangularity < 0.55 or extent < 0.42:
        return None
    confidence = clamp(
        0.45 * rectangularity
        + 0.30 * min(1.0, extent)
        + 0.15 * min(1.0, (area / page_area) / 0.12)
        + 0.10 * min(1.0, min(w / page_width, h / page_height) / 0.25),
        0.0,
        0.99,
    )
    return PanelCandidate(
        x=max(0, x),
        y=max(0, y),
        width=min(w, page_width - x),
        height=min(h, page_height - y),
        confidence=round(confidence, 3),
        meta={"rectangularity": round(rectangularity, 3), "extent": round(extent, 3)},
    )


def _merge_candidates(candidates: list[PanelCandidate]) -> list[PanelCandidate]:
    ordered = sorted(candidates, key=lambda c: (c.confidence, c.area), reverse=True)
    kept: list[PanelCandidate] = []
    for candidate in ordered:
        duplicate = False
        for existing in kept:
            overlap = iou(candidate, existing)
            if overlap > 0.30:
                duplicate = True
                break
            margin_x = max(2, int(existing.width * 0.01))
            margin_y = max(2, int(existing.height * 0.01))
            if (
                candidate.x >= existing.x - margin_x
                and candidate.y >= existing.y - margin_y
                and candidate.x + candidate.width <= existing.x + existing.width + margin_x
                and candidate.y + candidate.height <= existing.y + existing.height + margin_y
                and candidate.area < existing.area * 0.9
            ):
                duplicate = True
                break
        if not duplicate:
            kept.append(candidate)
    return kept


def _grid_fallback(bgr: np.ndarray) -> list[PanelCandidate]:
    height, width = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    ink = (gray < np.percentile(gray, 30)).astype(np.uint8)
    row_profile = ink.mean(axis=1)
    col_profile = ink.mean(axis=0)
    row_gaps = np.where(row_profile < row_profile.max() * 0.18)[0]
    col_gaps = np.where(col_profile < col_profile.max() * 0.18)[0]

    def split_ranges(gaps: np.ndarray, size: int) -> list[tuple[int, int]]:
        if len(gaps) == 0:
            return [(0, size)]
        ranges: list[tuple[int, int]] = []
        start = 0
        for index in range(1, len(gaps)):
            if gaps[index] - gaps[index - 1] > 2:
                ranges.append((start, int(gaps[index - 1])))
                start = int(gaps[index])
        ranges.append((start, int(gaps[-1])))
        cleaned = []
        for a, b in ranges:
            if b - a > size * 0.1:
                cleaned.append((a, b))
        return cleaned or [(0, size)]

    rows = split_ranges(row_gaps, height)
    cols = split_ranges(col_gaps, width)
    candidates: list[PanelCandidate] = []
    for row_start, row_end in rows:
        for col_start, col_end in cols:
            w = col_end - col_start
            h = row_end - row_start
            if w < width * 0.12 or h < height * 0.12:
                continue
            candidates.append(
                PanelCandidate(
                    x=col_start,
                    y=row_start,
                    width=w,
                    height=h,
                    confidence=0.35,
                    method="grid_fallback",
                )
            )
    return candidates


def detect_panels(data: bytes, mode: str = "multi") -> tuple[list[PanelCandidate], np.ndarray]:
    loaded = load_image(data)
    working = loaded.bgr
    if loaded.width > 300 or loaded.height > 300:
        quad = detect_document_quad(working)
        if quad is not None:
            page_area = working.shape[0] * working.shape[1]
            contour_area = float(cv2.contourArea(quad.reshape(-1, 1, 2)))
            if 0.45 * page_area < contour_area < 0.995 * page_area:
                working = perspective_correct(working, quad)
    working, _ = resize_max(working, 2400)
    height, width = working.shape[:2]

    if mode == "single":
        return [PanelCandidate(0, 0, width, height, 1.0, "single_frame")], working

    _, mask = enhance_for_detection(working)
    contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    candidates = [
        candidate
        for contour in contours
        if (candidate := _candidate_from_contour(contour, width, height)) is not None
    ]
    merged = _merge_candidates(candidates)
    if len(merged) < 2:
        fallback = _grid_fallback(working)
        merged = _merge_candidates(merged + fallback)
    if not merged:
        merged = [PanelCandidate(0, 0, width, height, 0.25, "page_fallback")]
    return merged, working


def reading_order(
    candidates: list[PanelCandidate], direction: str = "ltr"
) -> list[PanelCandidate]:
    if not candidates:
        return []
    heights = [c.height for c in candidates]
    tolerance = max(12, int(np.median(heights) * 0.55))
    rows: list[list[PanelCandidate]] = []
    for candidate in sorted(candidates, key=lambda c: c.y + c.height / 2):
        center = candidate.y + candidate.height / 2
        placed = False
        for row in rows:
            row_center = np.mean([c.y + c.height / 2 for c in row])
            if abs(center - row_center) <= tolerance:
                row.append(candidate)
                placed = True
                break
        if not placed:
            rows.append([candidate])
    ordered: list[PanelCandidate] = []
    for row in rows:
        row.sort(key=lambda c: c.x, reverse=(direction == "rtl"))
        ordered.extend(row)
    return ordered


def crop_panel(bgr: np.ndarray, candidate: PanelCandidate, padding: float = 0.006) -> np.ndarray:
    height, width = bgr.shape[:2]
    px = int(candidate.width * padding)
    py = int(candidate.height * padding)
    x1 = max(0, candidate.x - px)
    y1 = max(0, candidate.y - py)
    x2 = min(width, candidate.x + candidate.width + px)
    y2 = min(height, candidate.y + candidate.height + py)
    return bgr[y1:y2, x1:x2].copy()
