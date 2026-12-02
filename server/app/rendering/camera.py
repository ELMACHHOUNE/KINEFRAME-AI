from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass
class Transform:
    x: float = 0.5
    y: float = 0.5
    scale: float = 1.0
    rotation: float = 0.0
    shake: float = 0.0
    opacity: float = 1.0


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def ease(value: float, kind: str = "ease_in_out") -> float:
    t = clamp(value, 0.0, 1.0)
    if kind == "linear":
        return t
    if kind == "ease_in":
        return t * t * t
    if kind == "ease_out":
        return 1 - (1 - t) ** 3
    return t * t * (3 - 2 * t)


def interpolate(
    keyframes: list[dict[str, Any]] | list[Any],
    frame: int,
    duration_frames: int,
    *,
    default: Transform | None = None,
) -> Transform:
    base = default or Transform()
    if not keyframes:
        return base
    normalized: list[dict[str, Any]] = []
    for item in keyframes:
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        position = item.get("position") or {}
        normalized.append(
            {
                "time_frames": int(item.get("time_frames", 0)),
                "x": float(position.get("x", item.get("x", 0.5))),
                "y": float(position.get("y", item.get("y", 0.5))),
                "scale": float(item.get("scale", 1.0)),
                "rotation": float(item.get("rotation", 0.0)),
                "shake": float(item.get("shake", 0.0)),
                "easing": item.get("easing", "ease_in_out"),
            }
        )
    normalized.sort(key=lambda item: item["time_frames"])
    frame = clamp(frame, 0, max(0, duration_frames))
    if frame <= normalized[0]["time_frames"]:
        return _to_transform(normalized[0])
    if frame >= normalized[-1]["time_frames"]:
        return _to_transform(normalized[-1])
    for index in range(len(normalized) - 1):
        start = normalized[index]
        end = normalized[index + 1]
        if start["time_frames"] <= frame <= end["time_frames"]:
            span = max(1, end["time_frames"] - start["time_frames"])
            t = ease((frame - start["time_frames"]) / span, start["easing"])
            return Transform(
                x=start["x"] + (end["x"] - start["x"]) * t,
                y=start["y"] + (end["y"] - start["y"]) * t,
                scale=start["scale"] + (end["scale"] - start["scale"]) * t,
                rotation=start["rotation"] + (end["rotation"] - start["rotation"]) * t,
                shake=start["shake"] + (end["shake"] - start["shake"]) * t,
            )
    return _to_transform(normalized[-1])


def _to_transform(item: dict[str, Any]) -> Transform:
    return Transform(
        x=item["x"],
        y=item["y"],
        scale=item["scale"],
        rotation=item["rotation"],
        shake=item.get("shake", 0.0),
    )


def viewport_transform(
    transform: Transform, stage_width: float, stage_height: float
) -> dict[str, float]:
    scale = clamp(transform.scale, 0.5, 4.0)
    return {
        "width": stage_width * scale,
        "height": stage_height * scale,
        "offsetX": stage_width / 2 - transform.x * stage_width * scale,
        "offsetY": stage_height / 2 - transform.y * stage_height * scale,
        "rotation": transform.rotation,
    }


def _ease_expr(t_expr: str, kind: str) -> str:
    t = f"min(1,max(0,{t_expr}))"
    if kind == "linear":
        return t
    if kind == "ease_in":
        return f"({t})*({t})*({t})"
    if kind == "ease_out":
        return f"(1-(1-({t}))*(1-({t}))*(1-({t})))"
    return f"({t})*({t})*(3-2*({t}))"


def _piecewise(
    keyframes: list[dict[str, Any]], duration_frames: int, value_key: str, variable: str = "on"
) -> str:
    frames = []
    for keyframe in keyframes:
        if hasattr(keyframe, "model_dump"):
            keyframe = keyframe.model_dump()
        position = keyframe.get("position") or {}
        if value_key == "x":
            value = float(position.get("x", 0.5))
        elif value_key == "y":
            value = float(position.get("y", 0.5))
        else:
            value = float(keyframe.get(value_key, 0.0))
        frames.append(
            {
                "time": int(keyframe.get("time_frames", 0)),
                "value": value,
                "easing": keyframe.get("easing", "ease_in_out"),
            }
        )
    frames.sort(key=lambda item: item["time"])
    if not frames:
        return "0.5" if value_key in {"x", "y"} else "1"
    if len(frames) == 1:
        return f"{frames[0]['value']:.6f}"
    expr = f"{frames[-1]['value']:.6f}"
    for index in range(len(frames) - 2, -1, -1):
        start = frames[index]
        end = frames[index + 1]
        span = max(1, end["time"] - start["time"])
        t_expr = f"({variable}-{start['time']})/{span}"
        eased = _ease_expr(t_expr, start["easing"])
        segment = f"({start['value']:.6f}+({end['value']:.6f}-{start['value']:.6f})*({eased}))"
        expr = f"if(lt({variable},{end['time']}),{segment},{expr})"
    return expr


def keyframes_to_zoompan(
    keyframes: list[dict[str, Any]],
    *,
    duration_frames: int,
    output_width: int,
    output_height: int,
    fps: int,
) -> dict[str, str]:
    input_width = output_width * 2
    input_height = output_height * 2
    scale_expr = _piecewise(keyframes, duration_frames, "scale", "on")
    x_expr = _piecewise(keyframes, duration_frames, "x", "on")
    y_expr = _piecewise(keyframes, duration_frames, "y", "on")
    shake_expr = _piecewise(keyframes, duration_frames, "shake", "on")
    z = f"min(4,max(0.5,{scale_expr}))"
    border_x = f"({input_width}-{input_width}/({z}))"
    border_y = f"({input_height}-{input_height}/({z}))"
    center_x = f"({x_expr}*{input_width}-{input_width}/(2*({z})))"
    center_y = f"({y_expr}*{input_height}-{input_height}/(2*({z})))"
    shake_x = f"({shake_expr}*{input_width}*0.012*sin(on*2.1))"
    shake_y = f"({shake_expr}*{input_height}*0.009*cos(on*1.7))"
    x = f"min({border_x},max(0,{center_x}+{shake_x}))"
    y = f"min({border_y},max(0,{center_y}+{shake_y}))"
    return {"z": z, "x": x, "y": y}


def rotation_filter_expression(
    keyframes: list[dict[str, Any]], duration_frames: int, fps: int
) -> str:
    deg = _piecewise(keyframes, duration_frames, "rotation", "on")
    radians = f"({deg})*PI/180"
    return radians


def max_rotation(keyframes: list[dict[str, Any]]) -> float:
    result = 0.0
    for keyframe in keyframes:
        if hasattr(keyframe, "model_dump"):
            keyframe = keyframe.model_dump()
        result = max(result, abs(float(keyframe.get("rotation", 0.0))))
    return result


def blend(a: Transform, b: Transform, t: float) -> Transform:
    return Transform(
        x=a.x + (b.x - a.x) * t,
        y=a.y + (b.y - a.y) * t,
        scale=a.scale + (b.scale - a.scale) * t,
        rotation=a.rotation + (b.rotation - a.rotation) * t,
        shake=a.shake + (b.shake - a.shake) * t,
    )


def ken_burns_start_end(
    movement: str, intensity: float, focus_x: float, focus_y: float
) -> tuple[dict[str, float], dict[str, float]]:
    intensity = clamp(intensity, 0, 1)
    start = {"x": 0.5, "y": 0.5, "scale": 1.0}
    end = {"x": 0.5, "y": 0.5, "scale": 1.0}
    travel = 0.05 + intensity * 0.22
    zoom = 1.0 + intensity * 0.35
    mapping = {
        "pan_left": ({"x": 0.5 + travel / 2, "y": 0.5, "scale": 1.06}, {"x": 0.5 - travel / 2, "y": 0.5, "scale": 1.06}),
        "pan_right": ({"x": 0.5 - travel / 2, "y": 0.5, "scale": 1.06}, {"x": 0.5 + travel / 2, "y": 0.5, "scale": 1.06}),
        "tilt_up": ({"x": 0.5, "y": 0.5 + travel / 2, "scale": 1.06}, {"x": 0.5, "y": 0.5 - travel / 2, "scale": 1.06}),
        "tilt_down": ({"x": 0.5, "y": 0.5 - travel / 2, "scale": 1.06}, {"x": 0.5, "y": 0.5 + travel / 2, "scale": 1.06}),
        "zoom_in": ({"x": focus_x, "y": focus_y, "scale": 1.0}, {"x": focus_x, "y": focus_y, "scale": zoom}),
        "zoom_out": ({"x": focus_x, "y": focus_y, "scale": zoom}, {"x": focus_x, "y": focus_y, "scale": 1.0}),
        "dolly_in": ({"x": 0.5, "y": 0.5, "scale": 1.0}, {"x": focus_x, "y": focus_y, "scale": 1.0 + intensity * 0.5}),
        "dolly_out": ({"x": focus_x, "y": focus_y, "scale": 1.0 + intensity * 0.5}, {"x": 0.5, "y": 0.5, "scale": 1.0}),
        "tracking": ({"x": 0.5 + travel / 2, "y": 0.5, "scale": 1.08}, {"x": 0.5 - travel / 2, "y": 0.5, "scale": 1.08}),
        "vertical": ({"x": 0.5, "y": 0.5 + travel / 3, "scale": 1.05}, {"x": 0.5, "y": 0.5 - travel / 3, "scale": 1.05}),
    }
    if movement in mapping:
        start, end = mapping[movement]
    elif movement == "handheld":
        start = {"x": 0.5, "y": 0.5, "scale": 1.04}
        end = {"x": 0.5, "y": 0.5, "scale": 1.04}
    return start, end


def frame_to_seconds(frame: int, fps: int) -> float:
    return frame / max(1, fps)


def seconds_to_frame(seconds: float, fps: int) -> int:
    return int(math.floor(seconds * fps + 0.5))
