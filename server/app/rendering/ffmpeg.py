from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.exceptions import RenderError
from app.rendering.camera import keyframes_to_zoompan, max_rotation, rotation_filter_expression

PRESETS = {
    "draft": ("veryfast", 28),
    "standard": ("medium", 23),
    "high": ("slow", 18),
}
TRANSITION_MAP = {
    "cut": "fade",
    "fade_in": "fade",
    "fade_out": "fade",
    "cross_dissolve": "dissolve",
    "dip_to_black": "fadeblack",
    "dip_to_white": "fadewhite",
    "wipe": "wipeleft",
}


def _esc(expression: str) -> str:
    return expression.replace(",", r"\,")


def run_ffmpeg(args: list[str], *, timeout: int | None = None) -> None:
    command = [settings.ffmpeg_binary, "-hide_banner", "-nostdin", "-y", *args]
    try:
        result = subprocess.run(  # noqa: S603 - argument array, no shell
            command,
            capture_output=True,
            text=True,
            timeout=timeout or settings.render_timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderError("FFmpeg timed out") from exc
    except FileNotFoundError as exc:
        raise RenderError("FFmpeg binary was not found") from exc
    if result.returncode != 0:
        tail = (result.stderr or "")[-2000:]
        raise RenderError("FFmpeg failed", details={"stderr": tail})


def shot_filter(
    *,
    keyframes: list[Any],
    duration_frames: int,
    width: int,
    height: int,
    fps: int,
) -> str:
    width * 2
    height * 2
    has_rotation = max_rotation(keyframes) > 0.05
    if has_rotation:
        zoom_width = int(width * 1.3) // 2 * 2
        zoom_height = int(height * 1.3) // 2 * 2
    else:
        zoom_width = width
        zoom_height = height
    expressions = keyframes_to_zoompan(
        keyframes,
        duration_frames=duration_frames,
        output_width=zoom_width,
        output_height=zoom_height,
        fps=fps,
    )
    zoompan = (
        f"zoompan=z='{_esc(expressions['z'])}'"
        f":x='{_esc(expressions['x'])}'"
        f":y='{_esc(expressions['y'])}'"
        f":d=1:s={zoom_width}x{zoom_height}:fps={fps}"
    )
    chain = [
        f"scale={zoom_width * 2}:{zoom_height * 2}:force_original_aspect_ratio=increase",
        f"crop={zoom_width * 2}:{zoom_height * 2}",
        "setsar=1",
        zoompan,
    ]
    if has_rotation:
        rotation_expr = rotation_filter_expression(keyframes, duration_frames, fps)
        chain.append(
            f"rotate=a='{_esc(rotation_expr)}':ow={zoom_width}:oh={zoom_height}:c=black"
        )
        chain.append(
            f"crop={width}:{height}:{(zoom_width - width) // 2}:{(zoom_height - height) // 2}"
        )
    chain.append("format=yuv420p")
    return ",".join(chain)


def render_shot(
    *,
    image_path: Path,
    output_path: Path,
    keyframes: list[Any],
    duration_frames: int,
    width: int,
    height: int,
    fps: int,
    quality: str = "standard",
    background_color: str = "#000000",
) -> None:
    preset, crf = PRESETS.get(quality, PRESETS["standard"])
    filter_chain = shot_filter(
        keyframes=keyframes,
        duration_frames=duration_frames,
        width=width,
        height=height,
        fps=fps,
    )
    color = background_color.lstrip("#") or "000000"
    if len(color) == 3:
        color = "".join(channel * 2 for channel in color)
    args = [
        "-f",
        "lavfi",
        "-i",
        f"color=c=0x{color}:s={width}x{height}:r={fps}",
        "-loop",
        "1",
        "-framerate",
        str(fps),
        "-i",
        str(image_path),
        "-filter_complex",
        f"[1:v]{filter_chain}[v]",
        "-map",
        "[v]",
        "-frames:v",
        str(max(1, duration_frames)),
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(crf),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    run_ffmpeg(args)


def combine_clips(
    *,
    clip_paths: list[Path],
    transitions: list[dict[str, Any]],
    durations_frames: list[int],
    output_path: Path,
    fps: int,
    width: int,
    height: int,
    quality: str = "standard",
) -> None:
    if not clip_paths:
        raise RenderError("No clips to combine")
    if len(clip_paths) == 1:
        shutil.copyfile(clip_paths[0], output_path)
        return
    preset, crf = PRESETS.get(quality, PRESETS["standard"])
    args: list[str] = ["-i", str(clip_paths[0])]
    for path in clip_paths[1:]:
        args.extend(["-i", str(path)])
    chains: list[str] = []
    for index in range(len(clip_paths)):
        chains.append(
            f"[{index}:v]settb=AVTB,setpts=PTS-STARTPTS,"
            f"scale={width}:{height},setsar=1,format=yuv420p[src{index}]"
        )
    previous = "src0"
    previous_duration = durations_frames[0] / fps
    for index in range(1, len(clip_paths)):
        transition = transitions[index - 1] if index - 1 < len(transitions) else {"type": "cut", "duration_frames": 0}
        transition_type = transition.get("type", "cut")
        transition_frames = int(transition.get("duration_frames", 0))
        if transition_type == "cut" or transition_frames <= 0:
            label = f"v{index}"
            chains.append(f"[{previous}][src{index}]concat=n=2:v=1:a=0[{label}]")
            previous = label
            previous_duration += durations_frames[index] / fps
        else:
            duration = min(
                transition_frames / fps,
                previous_duration * 0.5,
                durations_frames[index] / fps * 0.5,
            )
            if duration < 0.04:
                label = f"v{index}"
                chains.append(f"[{previous}][src{index}]concat=n=2:v=1:a=0[{label}]")
                previous = label
                previous_duration += durations_frames[index] / fps
                continue
            offset = max(0.0, previous_duration - duration)
            label = f"v{index}"
            xfade = TRANSITION_MAP.get(transition_type, "fade")
            chains.append(
                f"[{previous}][src{index}]xfade=transition={xfade}:duration={duration:.4f}:offset={offset:.4f}[{label}]"
            )
            previous = label
            previous_duration = previous_duration + durations_frames[index] / fps - duration
    filter_complex = ";".join(chains)
    args.extend(
        [
            "-filter_complex",
            filter_complex,
            "-map",
            f"[{previous}]",
            "-c:v",
            "libx264",
            "-preset",
            preset,
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-r",
            str(fps),
            "-s",
            f"{width}x{height}",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    run_ffmpeg(args)


def build_audio_filter(audio_clips: list[dict[str, Any]], fps: int) -> tuple[list[str], str | None]:
    if not audio_clips:
        return [], None
    args: list[str] = []
    chains: list[str] = []
    labels: list[str] = []
    input_index = 1
    for clip in audio_clips:
        asset_path = clip.get("path")
        if not asset_path:
            continue
        trim_start = float(clip.get("trim_start_frames", 0)) / fps
        duration = float(clip.get("duration_frames", 0)) / fps
        start = float(clip.get("start_frame", 0)) / fps
        args.extend(["-ss", f"{trim_start:.4f}", "-t", f"{duration:.4f}", "-i", str(asset_path)])
        volume = max(0.0, float(clip.get("volume", 1.0)))
        filters = [f"volume={volume:.3f}"]
        fade_in = float(clip.get("fade_in_frames", 0)) / fps
        fade_out = float(clip.get("fade_out_frames", 0)) / fps
        if fade_in > 0:
            filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
        if fade_out > 0:
            filters.append(f"afade=t=out:st={max(0.0, duration - fade_out):.3f}:d={fade_out:.3f}")
        delay_ms = int(start * 1000)
        filters.append(f"adelay={delay_ms}|{delay_ms}")
        label = f"a{input_index}"
        chains.append(f"[{input_index}:a]{','.join(filters)}[{label}]")
        labels.append(f"[{label}]")
        input_index += 1
    if not labels:
        return args, None
    if len(labels) == 1:
        chains.append(f"{labels[0]}alimiter=limit=0.95[aout]")
    else:
        chains.append(
            "".join(labels)
            + f"amix=inputs={len(labels)}:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
        )
    return args, ";".join(chains)


def mux_final(
    *,
    video_path: Path,
    output_path: Path,
    audio_clips: list[dict[str, Any]],
    fps: int,
    duration_seconds: float,
    quality: str,
    srt_path: Path | None = None,
) -> None:
    preset, crf = PRESETS.get(quality, PRESETS["standard"])
    args = ["-i", str(video_path)]
    audio_args, audio_filter = build_audio_filter(audio_clips, fps)
    args.extend(audio_args)
    filters: list[str] = []
    mapping: list[str] = ["-map", "0:v:0"]
    if srt_path is not None:
        safe_path = str(srt_path).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")
        filters.append(f"[0:v]subtitles='{safe_path}'[vout]")
        mapping = ["-map", "[vout]"]
    else:
        mapping = ["-map", "0:v:0"]
    if audio_filter:
        filters.append(audio_filter)
        mapping.extend(["-map", "[aout]"])
    if filters:
        args.extend(["-filter_complex", ";".join(filters)])
    args.extend(mapping)
    is_webm = output_path.suffix.lower() == ".webm"
    args.extend(["-pix_fmt", "yuv420p", "-r", str(fps), "-t", f"{duration_seconds:.4f}"])
    if is_webm:
        vp9_crf = {"draft": 40, "standard": 32, "high": 28}.get(quality, 32)
        args.extend(
            [
                "-c:v",
                "libvpx-vp9",
                "-crf",
                str(vp9_crf),
                "-b:v",
                "0",
                "-row-mt",
                "1",
                "-deadline",
                "good",
                "-cpu-used",
                "2",
            ]
        )
        if audio_filter:
            args.extend(["-c:a", "libopus", "-b:a", "160k"])
    else:
        args.extend(
            [
                "-c:v",
                "libx264",
                "-preset",
                preset,
                "-crf",
                str(crf),
                "-movflags",
                "+faststart",
            ]
        )
        if audio_filter:
            args.extend(["-c:a", "aac", "-b:a", "192k"])
    args.append(str(output_path))
    run_ffmpeg(args)


def probe(path: Path) -> dict[str, Any]:
    try:
        result = subprocess.run(  # noqa: S603 - argument array, no shell
            [
                settings.ffprobe_binary,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except FileNotFoundError as exc:
        raise RenderError("FFprobe binary was not found") from exc
    if result.returncode != 0:
        raise RenderError("FFprobe validation failed", details={"stderr": result.stderr[-1000:]})
    return json.loads(result.stdout or "{}")


def probe_summary(path: Path) -> dict[str, Any]:
    data = probe(path)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    rate = video.get("avg_frame_rate") or video.get("r_frame_rate") or "0/1"
    try:
        numerator, denominator = rate.split("/")
        fps = float(numerator) / float(denominator or 1)
    except (ValueError, ZeroDivisionError):
        fps = 0.0
    return {
        "duration": float(data.get("format", {}).get("duration") or 0),
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "fps": round(fps, 3),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "has_audio": audio is not None,
        "size_bytes": int(data.get("format", {}).get("size") or 0),
    }


def validate_output(
    path: Path,
    *,
    expected_duration: float,
    expected_width: int,
    expected_height: int,
    expected_fps: int,
) -> dict[str, Any]:
    summary = probe_summary(path)
    if summary["width"] != expected_width or summary["height"] != expected_height:
        raise RenderError(
            "Rendered resolution does not match timeline",
            details={"expected": [expected_width, expected_height], "actual": [summary["width"], summary["height"]]},
        )
    if abs(summary["duration"] - expected_duration) > max(1.0, expected_duration * 0.05):
        raise RenderError(
            "Rendered duration is outside tolerance",
            details={"expected": expected_duration, "actual": summary["duration"]},
        )
    if abs(summary["fps"] - expected_fps) > 0.6:
        raise RenderError(
            "Rendered frame rate is outside tolerance",
            details={"expected": expected_fps, "actual": summary["fps"]},
        )
    return summary


def extract_thumbnail(video: Path, output: Path, at_seconds: float = 1.0) -> None:
    run_ffmpeg(["-ss", f"{max(0.0, at_seconds):.2f}", "-i", str(video), "-frames:v", "1", str(output)])


ProgressCallback = Callable[[str, float, str], None]
