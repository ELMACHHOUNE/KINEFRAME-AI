from __future__ import annotations

import io
import math
import random
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PANEL_WIDTH = 1280
PANEL_HEIGHT = 720


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _grain(image: Image.Image, strength: int = 10) -> Image.Image:
    random.seed(11)
    noise = Image.effect_noise((image.width, image.height), strength).convert("L")
    noise = noise.filter(ImageFilter.GaussianBlur(0.4))
    overlay = Image.merge("RGB", (noise, noise, noise)).convert("RGB")
    return Image.blend(image, overlay, 0.06)


def _paper_background() -> Image.Image:
    image = Image.new("RGB", (PANEL_WIDTH, PANEL_HEIGHT), (238, 232, 219))
    draw = ImageDraw.Draw(image)
    for _ in range(1200):
        x = random.randint(0, PANEL_WIDTH)
        y = random.randint(0, PANEL_HEIGHT)
        shade = random.randint(205, 235)
        draw.point((x, y), fill=(shade, shade - 4, shade - 10))
    return image


def _panel_frame(image: Image.Image, number: int, note: str) -> Image.Image:
    draw = ImageDraw.Draw(image)
    draw.rectangle([22, 22, PANEL_WIDTH - 22, PANEL_HEIGHT - 22], outline=(28, 28, 32), width=5)
    draw.rectangle([34, 34, PANEL_WIDTH - 34, PANEL_HEIGHT - 34], outline=(90, 88, 92), width=1)
    font = _font(28)
    draw.text((48, 44), f"{number:02d}", fill=(36, 34, 40), font=font)
    draw.text((PANEL_WIDTH - 330, PANEL_HEIGHT - 64), note, fill=(58, 55, 62), font=_font(24))
    return _grain(image)


def _city_sunset() -> Image.Image:
    image = _paper_background()
    draw = ImageDraw.Draw(image)
    for y in range(120, 560):
        t = (y - 120) / 440
        color = (
            int(245 - t * 40),
            int(176 - t * 70),
            int(116 + t * 20),
        )
        draw.line([(40, y), (PANEL_WIDTH - 40, y)], fill=color, width=1)
    draw.ellipse([820, 220, 980, 380], fill=(250, 206, 132), outline=(70, 58, 52), width=3)
    skyline = [
        (80, 360, 210, 560),
        (210, 300, 320, 560),
        (320, 390, 450, 560),
        (460, 260, 610, 560),
        (610, 340, 720, 560),
        (760, 410, 880, 560),
        (900, 330, 1050, 560),
        (1050, 380, 1200, 560),
    ]
    for left, top, right, bottom in skyline:
        draw.rectangle([left, top, right, bottom], fill=(58, 58, 70), outline=(30, 30, 36), width=3)
        for wy in range(top + 26, bottom - 30, 42):
            for wx in range(left + 18, right - 22, 34):
                if random.random() > 0.42:
                    draw.rectangle([wx, wy, wx + 12, wy + 16], fill=(232, 196, 120))
    draw.line([(40, 560), (PANEL_WIDTH - 40, 560)], fill=(34, 32, 38), width=4)
    for bx, by in [(620, 160), (660, 145), (700, 168)]:
        draw.arc([bx - 14, by - 6, bx + 14, by + 10], 200, 340, fill=(40, 38, 44), width=2)
    return _panel_frame(image, 1, "WIDE - SLOW PAN")


def _character_window() -> Image.Image:
    image = _paper_background()
    draw = ImageDraw.Draw(image)
    draw.rectangle([70, 60, 1210, 660], outline=(50, 46, 52), width=3)
    draw.rectangle([760, 110, 1130, 540], outline=(45, 42, 50), width=7)
    draw.rectangle([770, 120, 1120, 530], fill=(204, 219, 226))
    draw.line([(945, 120), (945, 530)], fill=(45, 42, 50), width=6)
    draw.line([(770, 325), (1120, 325)], fill=(45, 42, 50), width=6)
    draw.polygon([(800, 530), (1110, 530), (1190, 660), (730, 660)], fill=(224, 208, 176))
    draw.ellipse([390, 170, 540, 330], outline=(38, 35, 42), width=5)
    draw.arc([380, 150, 550, 310], 200, 340, fill=(38, 35, 42), width=6)
    draw.line([(465, 330), (455, 480)], fill=(38, 35, 42), width=6)
    draw.line([(455, 480), (390, 650)], fill=(38, 35, 42), width=7)
    draw.line([(455, 480), (520, 650)], fill=(38, 35, 42), width=7)
    draw.line([(462, 370), (350, 470)], fill=(38, 35, 42), width=6)
    draw.line([(462, 370), (610, 430)], fill=(38, 35, 42), width=6)
    draw.ellipse([430, 230, 478, 244], fill=(38, 35, 42))
    draw.arc([425, 215, 490, 270], 200, 340, fill=(38, 35, 42), width=3)
    return _panel_frame(image, 2, "MEDIUM - ZOOM IN")


def _letter_closeup() -> Image.Image:
    image = _paper_background()
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([300, 120, 1000, 610], radius=8, fill=(250, 246, 232), outline=(50, 46, 54), width=4)
    for index in range(10):
        y = 200 + index * 38
        points = []
        for x in range(350, 940, 20):
            points.append((x, y + random.randint(-3, 3)))
        draw.line(points, fill=(60, 58, 68), width=3)
    draw.line([(350, 200), (760, 200)], fill=(42, 40, 48), width=5)
    draw.ellipse([780, 470, 930, 610], outline=(52, 48, 58), width=4)
    draw.arc([790, 500, 910, 590], 200, 340, fill=(52, 48, 58), width=4)
    return _panel_frame(image, 3, "INSERT - STATIC")


def _over_shoulder() -> Image.Image:
    image = _paper_background()
    draw = ImageDraw.Draw(image)
    draw.rectangle([760, 100, 1150, 560], outline=(45, 42, 50), width=6)
    draw.rectangle([770, 110, 1140, 550], fill=(203, 216, 222))
    draw.line([(955, 110), (955, 550)], fill=(45, 42, 50), width=5)
    draw.ellipse([210, 130, 520, 520], fill=(56, 52, 62), outline=(34, 32, 40), width=5)
    draw.ellipse([300, 200, 430, 330], fill=(238, 227, 207), outline=(40, 36, 44), width=3)
    draw.polygon([(220, 520), (520, 520), (700, 700), (120, 700)], fill=(52, 48, 58))
    draw.rounded_rectangle([520, 430, 900, 640], radius=6, fill=(250, 246, 232), outline=(50, 46, 54), width=3)
    for index in range(5):
        draw.line([(560, 470 + index * 30), (850, 470 + index * 30)], fill=(70, 66, 74), width=3)
    return _panel_frame(image, 4, "OTS - DOLLY IN")


def _face_closeup() -> Image.Image:
    image = _paper_background()
    draw = ImageDraw.Draw(image)
    draw.ellipse([370, 60, 900, 690], fill=(238, 227, 208), outline=(36, 33, 42), width=6)
    draw.chord([360, 30, 910, 420], 180, 360, fill=(52, 46, 58))
    draw.line([(380, 300), (520, 300)], fill=(36, 33, 42), width=5)
    draw.line([(760, 300), (900, 300)], fill=(36, 33, 42), width=5)
    draw.ellipse([450, 290, 540, 360], fill=(251, 249, 242), outline=(36, 33, 42), width=4)
    draw.ellipse([750, 290, 840, 360], fill=(251, 249, 242), outline=(36, 33, 42), width=4)
    draw.ellipse([492, 315, 520, 345], fill=(46, 42, 52))
    draw.ellipse([780, 315, 808, 345], fill=(46, 42, 52))
    draw.line([(630, 350), (610, 470), (650, 490)], fill=(60, 56, 64), width=4)
    draw.arc([500, 470, 780, 620], 10, 170, fill=(80, 60, 62), width=5)
    draw.arc([470, 230, 580, 280], 200, 340, fill=(40, 36, 44), width=4)
    draw.arc([720, 230, 830, 280], 200, 340, fill=(40, 36, 44), width=4)
    return _panel_frame(image, 5, "CLOSE-UP - GENTLE ZOOM")


def _leaving_room() -> Image.Image:
    image = _paper_background()
    draw = ImageDraw.Draw(image)
    draw.rectangle([70, 60, 1210, 660], outline=(50, 46, 52), width=3)
    draw.rectangle([460, 90, 830, 660], fill=(28, 28, 34), outline=(42, 38, 46), width=5)
    draw.polygon([(480, 120), (810, 140), (790, 640), (500, 620)], fill=(222, 206, 170))
    draw.ellipse([560, 230, 640, 310], fill=(44, 40, 50))
    draw.polygon([(600, 300), (740, 330), (760, 650), (500, 650)], fill=(44, 40, 50))
    draw.line([(600, 330), (520, 450)], fill=(44, 40, 50), width=7)
    draw.line([(700, 350), (760, 430)], fill=(44, 40, 50), width=7)
    draw.rectangle([150, 460, 380, 610], outline=(48, 44, 52), width=4)
    draw.rectangle([900, 200, 1140, 420], outline=(48, 44, 52), width=4)
    draw.line([(900, 310), (1140, 310)], fill=(48, 44, 52), width=3)
    draw.line([(1020, 200), (1020, 420)], fill=(48, 44, 52), width=3)
    return _panel_frame(image, 6, "WIDE - SLOW ZOOM OUT")


def build_panels() -> list[tuple[str, bytes]]:
    images = [
        ("01-city-sunset.png", _city_sunset()),
        ("02-window.png", _character_window()),
        ("03-letter.png", _letter_closeup()),
        ("04-over-shoulder.png", _over_shoulder()),
        ("05-face.png", _face_closeup()),
        ("06-leaving.png", _leaving_room()),
    ]
    result = []
    for name, image in images:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        result.append((name, buffer.getvalue()))
    return result


def build_sheet(panels: list[tuple[str, bytes]]) -> bytes:
    sheet = Image.new("RGB", (1920, 1080), (232, 226, 214))
    draw = ImageDraw.Draw(sheet)
    draw.rectangle([10, 10, 1910, 1070], outline=(30, 28, 34), width=4)
    positions = [(40, 40), (680, 40), (1320, 40), (40, 560), (680, 560), (1320, 560)]
    for (name, data), (x, y) in zip(panels, positions):
        image = Image.open(io.BytesIO(data)).convert("RGB").resize((560, 315))
        sheet.paste(image, (x, y))
        draw.rectangle([x - 2, y - 2, x + 562, y + 317], outline=(34, 32, 40), width=3)
    return _to_png(_grain(sheet))


def _to_png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


DEMO_SHOTS = [
    {
        "shot_size": "wide_shot",
        "camera_angle": "eye_level",
        "composition_tags": ["establishing_shot", "rule_of_thirds"],
        "narrative_purpose": "establish_scene",
        "camera_movement": "pan_right",
        "intensity": 0.22,
        "duration": 5.0,
        "transition": "cut",
        "description": "A city skyline at sunset, roofs and windows glowing in warm light.",
    },
    {
        "shot_size": "medium_shot",
        "camera_angle": "eye_level",
        "composition_tags": ["rule_of_thirds"],
        "narrative_purpose": "introduce_character",
        "camera_movement": "zoom_in",
        "intensity": 0.16,
        "duration": 4.0,
        "transition": "cut",
        "description": "A character stands beside a tall window, looking outward.",
    },
    {
        "shot_size": "insert_shot",
        "camera_angle": "high_angle",
        "composition_tags": ["centered"],
        "narrative_purpose": "reveal_detail",
        "camera_movement": "static",
        "intensity": 0.0,
        "duration": 3.0,
        "transition": "cut",
        "description": "A handwritten letter fills the frame, lines of ink on paper.",
    },
    {
        "shot_size": "medium_close_up",
        "camera_angle": "over_the_shoulder",
        "composition_tags": ["over_the_shoulder"],
        "narrative_purpose": "deliver_dialogue",
        "camera_movement": "dolly_in",
        "intensity": 0.18,
        "duration": 4.5,
        "transition": "cross_dissolve",
        "description": "Over the character's shoulder, the letter is read in the window light.",
    },
    {
        "shot_size": "close_up",
        "camera_angle": "eye_level",
        "composition_tags": ["centered"],
        "narrative_purpose": "show_reaction",
        "camera_movement": "zoom_in",
        "intensity": 0.14,
        "duration": 3.5,
        "transition": "cut",
        "description": "The character's face fills the frame, eyes lowered toward the letter.",
    },
    {
        "shot_size": "wide_shot",
        "camera_angle": "eye_level",
        "composition_tags": ["establishing_shot"],
        "narrative_purpose": "resolution",
        "camera_movement": "zoom_out",
        "intensity": 0.2,
        "duration": 6.0,
        "transition": "cut",
        "description": "The character leaves through the bright doorway as the room recedes.",
    },
]
