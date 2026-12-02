from __future__ import annotations

import os
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from app.core.exceptions import RenderError
from app.rendering.ffmpeg import (
    combine_clips,
    extract_thumbnail,
    mux_final,
    probe_summary,
    render_shot,
    validate_output,
)
from app.schemas.timeline import Timeline

RESOLUTIONS = {
    "720p": 720,
    "1080p": 1080,
    "4k": 2160,
}
ASPECT_DIMENSIONS = {
    "16:9": (16, 9),
    "9:16": (9, 16),
    "1:1": (1, 1),
    "4:3": (4, 3),
    "2.39:1": (239, 100),
}


def output_dimensions(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    base_height = RESOLUTIONS.get(resolution, 1080)
    aspect_w, aspect_h = ASPECT_DIMENSIONS.get(aspect_ratio, (16, 9))
    if aspect_w >= aspect_h:
        height = base_height
        width = round(base_height * aspect_w / aspect_h)
    else:
        width = base_height
        height = round(base_height * aspect_h / aspect_w)
    width = max(16, width // 2 * 2)
    height = max(16, height // 2 * 2)
    return width, height


@dataclass
class RenderOptions:
    resolution: str = "1080p"
    fps: int = 24
    aspect_ratio: str = "16:9"
    format: str = "mp4"
    quality: str = "standard"
    background_color: str = "#000000"
    include_audio: bool = True
    burn_captions: bool = False


@dataclass
class RenderResult:
    path: Path
    thumbnail_path: Path | None
    width: int
    height: int
    fps: int
    duration_seconds: float
    total_frames: int
    summary: dict[str, Any] = field(default_factory=dict)
    srt_path: Path | None = None


Progress = Callable[[str, float, str], None]


def _sorted_video_clips(timeline: Timeline) -> list[Any]:
    track = next((track for track in timeline.tracks if track.type == "video"), None)
    if track is None or not track.clips:
        raise RenderError("Timeline has no video clips")
    return sorted(track.clips, key=lambda clip: clip.start_frame)


def _caption_srt(timeline: Timeline, path: Path, fps: int) -> bool:
    captions = []
    for track in timeline.tracks:
        if track.type != "caption":
            continue
        for clip in track.clips:
            text = (clip.text or "").strip()
            if not text:
                continue
            captions.append((clip.start_frame, clip.start_frame + clip.duration_frames, text))
    if not captions:
        return False
    captions.sort(key=lambda item: item[0])

    def format_time(frames: int) -> str:
        seconds = frames / max(1, fps)
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        millis = int((secs - int(secs)) * 1000)
        return f"{int(hours):02d}:{int(minutes):02d}:{int(secs):02d},{millis:03d}"

    lines = []
    for index, (start, end, text) in enumerate(captions, start=1):
        lines.extend(
            [str(index), f"{format_time(start)} --> {format_time(end)}", text.replace("\r", ""), ""]
        )
    path.write_text("\n".join(lines), encoding="utf-8")
    return True


def render_timeline(
    *,
    timeline: Timeline,
    assets: dict[str, dict[str, Any]],
    storage,
    options: RenderOptions,
    progress: Progress,
    cancel_event: threading.Event | None = None,
    workdir: Path | None = None,
) -> RenderResult:
    width, height = output_dimensions(options.aspect_ratio, options.resolution)
    fps = options.fps
    total_frames = timeline.total_frames
    if total_frames <= 0:
        clips = _sorted_video_clips(timeline)
        total_frames = max(clip.start_frame + clip.duration_frames for clip in clips)
    duration_seconds = total_frames / fps
    temp = Path(workdir) if workdir else Path(tempfile.mkdtemp(prefix="kineframe_render_"))
    temp.mkdir(parents=True, exist_ok=True)
    own_temp = workdir is None
    try:
        clips = _sorted_video_clips(timeline)
        shot_paths: list[Path] = []
        durations: list[int] = []
        transitions: list[dict[str, Any]] = []
        for index, clip in enumerate(clips):
            if cancel_event is not None and cancel_event.is_set():
                raise RenderError("Render cancelled", code="render_cancelled")
            if not clip.asset_id:
                raise RenderError(f"Clip {clip.id} has no source asset")
            asset = assets.get(clip.asset_id)
            if not asset:
                raise RenderError(f"Source asset {clip.asset_id} is missing")
            data = storage.read_bytes(asset["storage_key"])
            if hasattr(data, "__await__"):
                import asyncio

                data = asyncio.run(data)
            image_path = temp / f"source_{index}.img"
            image_path.write_bytes(data)
            shot_path = temp / f"shot_{index:03d}.mp4"
            base_progress = 4 + (index / max(1, len(clips))) * 72
            progress(
                "rendering",
                base_progress,
                f"Rendering shot {index + 1} of {len(clips)}",
            )
            render_shot(
                image_path=image_path,
                output_path=shot_path,
                keyframes=clip.camera_keyframes,
                duration_frames=clip.duration_frames,
                width=width,
                height=height,
                fps=fps,
                quality=options.quality,
                background_color=options.background_color,
            )
            shot_paths.append(shot_path)
            durations.append(clip.duration_frames)
            transitions.append(
                {
                    "type": clip.transition_out.type,
                    "duration_frames": clip.transition_out.duration_frames,
                    "duration_seconds": clip.transition_out.duration_frames / fps,
                }
            )
        if cancel_event is not None and cancel_event.is_set():
            raise RenderError("Render cancelled", code="render_cancelled")
        progress("compositing", 78, "Compositing shots and transitions")
        combined = temp / "combined.mp4"
        combine_clips(
            clip_paths=shot_paths,
            transitions=transitions,
            durations_frames=durations,
            output_path=combined,
            fps=fps,
            width=width,
            height=height,
            quality=options.quality,
        )

        audio_clips: list[dict[str, Any]] = []
        if options.include_audio:
            for track in timeline.tracks:
                if track.type != "audio" or track.muted:
                    continue
                for clip in track.clips:
                    if not clip.asset_id:
                        continue
                    asset = assets.get(clip.asset_id)
                    if not asset:
                        continue
                    data = storage.read_bytes(asset["storage_key"])
                    if hasattr(data, "__await__"):
                        import asyncio

                        data = asyncio.run(data)
                    audio_path = temp / f"audio_{len(audio_clips)}.bin"
                    audio_path.write_bytes(data)
                    audio_clips.append(
                        {
                            "path": audio_path,
                            "start_frame": clip.start_frame,
                            "duration_frames": clip.duration_frames,
                            "trim_start_frames": clip.trim_start_frames,
                            "volume": clip.volume,
                            "fade_in_frames": clip.fade_in_frames,
                            "fade_out_frames": clip.fade_out_frames,
                        }
                    )
        srt_path = None
        if options.burn_captions:
            candidate = temp / "captions.srt"
            if _caption_srt(timeline, candidate, fps):
                srt_path = candidate
        if cancel_event is not None and cancel_event.is_set():
            raise RenderError("Render cancelled", code="render_cancelled")
        progress("encoding", 88, "Encoding final animatic")
        extension = "webm" if options.format == "webm" else "mp4"
        final_path = temp / f"animatic.{extension}"
        mux_final(
            video_path=combined,
            output_path=final_path,
            audio_clips=audio_clips,
            fps=fps,
            duration_seconds=duration_seconds,
            quality=options.quality,
            srt_path=srt_path,
        )
        progress("validating", 95, "Validating output with FFprobe")
        summary = validate_output(
            final_path,
            expected_duration=duration_seconds,
            expected_width=width,
            expected_height=height,
            expected_fps=fps,
        )
        if options.format == "webm":
            if summary.get("video_codec") not in {"vp9", "vp8", "av1"}:
                raise RenderError("WebM container contains an unexpected codec")
        thumbnail = temp / "thumbnail.jpg"
        try:
            extract_thumbnail(final_path, thumbnail, min(1.0, duration_seconds / 2))
        except RenderError:
            thumbnail = None
        progress("finalizing", 98, "Finalizing render")
        return RenderResult(
            path=final_path,
            thumbnail_path=thumbnail,
            width=width,
            height=height,
            fps=fps,
            duration_seconds=round(summary["duration"], 3),
            total_frames=total_frames,
            summary=summary,
            srt_path=srt_path,
        )
    finally:
        if own_temp:
            # The caller streams the file before cleanup via explicit cleanup; keep until caller done.
            pass


def cleanup_temp(path: Path) -> None:
    try:
        for child in path.iterdir():
            try:
                child.unlink()
            except OSError:
                pass
        path.rmdir()
    except OSError:
        pass


def remove_file(path: Path | None) -> None:
    if path is None:
        return
    try:
        os.unlink(path)
    except OSError:
        pass
