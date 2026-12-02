from __future__ import annotations

import io

from PIL import Image, ImageDraw

from app.ai.vision.panels import detect_panels, reading_order


def synthetic_storyboard() -> bytes:
    image = Image.new("RGB", (1600, 900), "white")
    draw = ImageDraw.Draw(image)
    for x, y in [(60, 100), (840, 100)]:
        width = height = 700
        draw.rectangle([x, y, x + width, y + height], outline="black", width=9)
        draw.rectangle([x + 50, y + 50, x + width - 50, y + height - 50], outline="black", width=4)
        draw.ellipse([x + 240, y + 210, x + 460, y + 430], outline="black", width=6)
        draw.line([x + 60, y + height - 80, x + width - 60, y + 80], fill="black", width=6)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_nested_artwork_is_not_a_second_panel() -> None:
    panels, _ = detect_panels(synthetic_storyboard(), mode="multi")
    ordered = reading_order(panels)

    assert len(ordered) == 2
    assert ordered[0].x < ordered[1].x
    assert all(panel.method == "contour" for panel in ordered)
    assert all(panel.width > 650 and panel.height > 650 for panel in ordered)


def test_reading_order_right_to_left() -> None:
    panels, _ = detect_panels(synthetic_storyboard(), mode="multi")
    ordered = reading_order(panels, direction="rtl")

    assert len(ordered) == 2
    assert ordered[0].x > ordered[1].x
