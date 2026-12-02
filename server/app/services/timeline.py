from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.repositories.content import (
    RenderJobRepository,
    TimelineRepository,
    TimelineVersionRepository,
)
from app.repositories.projects import (
    AssetRepository,
    PanelRepository,
    ProjectRepository,
    ShotRepository,
)
from app.rendering.renderer import output_dimensions
from app.schemas.timeline import (
    CameraKeyframe,
    ClipTransition,
    Timeline,
    TimelineClip,
    TimelineTrack,
    TimelineUpdate,
    compute_total_frames,
    normalize_keyframes,
)
from app.utils import oid, seconds_to_frames, utcnow


class TimelineService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.panels = PanelRepository()
        self.shots = ShotRepository()
        self.assets = AssetRepository()
        self.timelines = TimelineRepository()
        self.versions = TimelineVersionRepository()
        self.jobs = RenderJobRepository()

    async def get(self, project_id: str, owner_id: str) -> dict[str, Any]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        timeline = await self.timelines.by_project(project_id)
        if not timeline:
            raise NotFoundError("Timeline not generated yet", code="timeline_not_found")
        return timeline

    async def build_from_shots(
        self,
        *,
        project_id: str,
        owner_id: str,
        shots: list[dict[str, Any]],
        fps: int,
    ) -> dict[str, Any]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        project_settings = project.get("settings", {})
        width, height = output_dimensions(
            project_settings.get("aspect_ratio", "16:9"),
            project_settings.get("resolution", "1080p"),
        )
        clips: list[TimelineClip] = []
        cursor = 0
        for index, shot in enumerate(shots):
            duration = max(1, int(shot.get("duration_frames", fps * 3)))
            keyframes = [
                CameraKeyframe.model_validate(item)
                for item in shot.get("camera_keyframes", [])
            ] or [
                CameraKeyframe(time_frames=0, position={"x": 0.5, "y": 0.5}, scale=1.0),
                CameraKeyframe(time_frames=max(1, duration - 1), position={"x": 0.5, "y": 0.5}, scale=1.0),
            ]
            keyframes = normalize_keyframes(keyframes, duration)
            transition = ClipTransition.model_validate(
                shot.get("transition_out", {"type": "cut", "duration_frames": 0})
            )
            clip = TimelineClip(
                id=f"clip_{index + 1:03d}",
                type="video",
                shot_id=shot["id"],
                panel_id=shot.get("panel_id"),
                asset_id=shot.get("panel_asset_id") or shot.get("asset_id"),
                name=shot.get("name") or f"Shot {index + 1:02d}",
                start_frame=cursor,
                duration_frames=duration,
                camera_keyframes=keyframes,
                transition_out=transition,
            )
            clips.append(clip)
            overlap = transition.duration_frames if index < len(shots) - 1 else 0
            cursor = cursor + duration - overlap
        tracks = [TimelineTrack(id="video_track_1", type="video", name="Video", clips=clips)]
        existing = await self.timelines.by_project(project_id)
        if existing:
            await self.versions.create_version(
                project_id=project_id,
                owner_id=owner_id,
                version=existing.get("revision", 1),
                timeline=existing,
                label="Before timeline regeneration",
            )
            for track in existing.get("tracks", []):
                if track.get("type") in {"audio", "caption"}:
                    tracks.append(TimelineTrack.model_validate(track))
        total = compute_total_frames(tracks)
        if total > settings.max_render_duration_seconds * fps:
            raise ValidationError("Timeline exceeds the maximum render duration")
        now = utcnow()
        version = (existing.get("revision", 0) + 1) if existing else 1
        doc = {
            "project_id": oid(project_id),
            "owner_id": oid(owner_id),
            "revision": version,
            "fps": fps,
            "width": width,
            "height": height,
            "aspect_ratio": project_settings.get("aspect_ratio", "16:9"),
            "total_frames": total,
            "tracks": [track.model_dump(mode="json") for track in tracks],
            "scene_markers": existing.get("scene_markers", []) if existing else [],
            "updated_at": now,
        }
        if existing:
            await self.timelines.col.update_one(
                {"project_id": oid(project_id)},
                {"$set": doc},
            )
        else:
            doc["created_at"] = now
            await self.timelines.create_timeline(doc)
        updated = await self.timelines.by_project(project_id)
        await self.projects.update(
            project_id,
            {"status": "ready", "cover_asset_id": oid(shots[0].get("panel_asset_id")) if shots[0].get("panel_asset_id") else None},
            owner_id=owner_id,
        )
        return updated or {}

    async def update(
        self, project_id: str, owner_id: str, payload: TimelineUpdate
    ) -> dict[str, Any]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        await self._validate_tracks(project_id, owner_id, payload.tracks)
        total = compute_total_frames(payload.tracks)
        max_frames = settings.max_render_duration_seconds * payload.fps
        if total <= 0:
            raise ValidationError("Timeline has no video content")
        if total > max_frames:
            raise ValidationError(
                f"Timeline exceeds the maximum of {settings.max_render_duration_seconds}s"
            )
        patch = {
            "fps": payload.fps,
            "width": payload.width,
            "height": payload.height,
            "aspect_ratio": payload.aspect_ratio,
            "total_frames": total,
            "tracks": [track.model_dump(mode="json") for track in payload.tracks],
            "scene_markers": [marker.model_dump(mode="json") for marker in payload.scene_markers],
        }
        updated = await self.timelines.update_cas(project_id, payload.revision, patch)
        if not updated:
            current = await self.timelines.by_project(project_id)
            raise ConflictError(
                "Timeline was modified by another session",
                code="timeline_conflict",
                details={"current_revision": current.get("revision") if current else None},
            )
        await self._sync_shots_from_timeline(project_id, owner_id, payload.tracks, payload.fps)
        return updated

    async def _validate_tracks(
        self, project_id: str, owner_id: str, tracks: list[TimelineTrack]
    ) -> None:
        project_assets, _ = await self.assets.list_project(project_id, limit=1000)
        asset_ids = {asset["id"] for asset in project_assets}
        project_shots = {shot["id"] for shot in await self.shots.list_project(project_id)}
        clip_count = 0
        video_tracks = [track for track in tracks if track.type == "video"]
        if len(video_tracks) != 1:
            raise ValidationError("Timeline must contain exactly one video track")
        for track in tracks:
            for clip in track.clips:
                clip_count += 1
                if clip_count > 400:
                    raise ValidationError("Timeline contains too many clips")
                if clip.asset_id and clip.asset_id not in asset_ids:
                    raise ValidationError("Timeline references an asset outside this project")
                if track.type == "video":
                    if not clip.shot_id or clip.shot_id not in project_shots:
                        raise ValidationError("Video clip references an unknown shot")
                    if not clip.camera_keyframes:
                        raise ValidationError("Video clips require at least one camera keyframe")
                if clip.duration_frames < 1:
                    raise ValidationError("Clip duration must be positive")

    async def _sync_shots_from_timeline(
        self, project_id: str, owner_id: str, tracks: list[TimelineTrack], fps: int
    ) -> None:
        for track in tracks:
            if track.type != "video":
                continue
            for clip in track.clips:
                if not clip.shot_id:
                    continue
                keyframes = clip.camera_keyframes
                await self.shots.update(
                    clip.shot_id,
                    {
                        "duration_frames": clip.duration_frames,
                        "camera_keyframes": [item.model_dump(mode="json") for item in keyframes],
                        "transition_out": clip.transition_out.model_dump(mode="json"),
                        "name": clip.name or None,
                    },
                    owner_id=owner_id,
                )
        _ = fps

    async def patch_shot(
        self, shot_id: str, owner_id: str, patch: dict[str, Any]
    ) -> dict[str, Any]:
        shot = await self.shots.get(shot_id, owner_id=owner_id)
        if not shot:
            raise NotFoundError("Shot not found", code="shot_not_found")
        if patch.get("camera_keyframes") is not None and patch.get("duration_frames"):
            patch["camera_keyframes"] = [
                item.model_dump(mode="json")
                for item in normalize_keyframes(patch["camera_keyframes"], patch["duration_frames"])
            ]
        elif patch.get("camera_keyframes") is not None:
            patch["camera_keyframes"] = [
                item.model_dump(mode="json") if hasattr(item, "model_dump") else item
                for item in patch["camera_keyframes"]
            ]
        if patch.get("transition_out") is not None and hasattr(patch["transition_out"], "model_dump"):
            patch["transition_out"] = patch["transition_out"].model_dump(mode="json")
        updated = await self.shots.update(shot_id, patch, owner_id=owner_id)
        if not updated:
            raise NotFoundError("Shot not found", code="shot_not_found")
        project_id = shot["project_id"]
        timeline = await self.timelines.by_project(project_id)
        if timeline:
            tracks = timeline.get("tracks", [])
            video = next((track for track in tracks if track.get("type") == "video"), None)
            if video:
                for clip in video.get("clips", []):
                    if clip.get("shot_id") == shot_id:
                        if "duration_frames" in patch:
                            clip["duration_frames"] = patch["duration_frames"]
                        if "camera_keyframes" in patch:
                            clip["camera_keyframes"] = patch["camera_keyframes"]
                        if "transition_out" in patch:
                            clip["transition_out"] = patch["transition_out"]
                        if "name" in patch:
                            clip["name"] = patch["name"]
                clips = sorted(video.get("clips", []), key=lambda c: c.get("start_frame", 0))
                cursor = 0
                for index, clip in enumerate(clips):
                    clip["start_frame"] = cursor
                    overlap = 0
                    if index < len(clips) - 1:
                        overlap = int(clip.get("transition_out", {}).get("duration_frames", 0))
                        overlap = min(overlap, clip["duration_frames"] // 2)
                    cursor = cursor + clip["duration_frames"] - overlap
                video["clips"] = clips
            parsed_tracks = [TimelineTrack.model_validate(track) for track in tracks]
            total = compute_total_frames(parsed_tracks)
            await self.timelines.col.update_one(
                {"project_id": oid(project_id)},
                {
                    "$set": {
                        "tracks": [track.model_dump(mode="json") for track in parsed_tracks],
                        "total_frames": total,
                        "revision": timeline.get("revision", 1) + 1,
                        "updated_at": utcnow(),
                    }
                },
            )
        return updated

    async def create_version(
        self, project_id: str, owner_id: str, label: str = ""
    ) -> dict[str, Any]:
        timeline = await self.timelines.by_project(project_id)
        if not timeline:
            raise NotFoundError("Timeline not generated yet", code="timeline_not_found")
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        version = await self.versions.create_version(
            project_id=project_id,
            owner_id=owner_id,
            version=timeline.get("revision", 1),
            timeline=timeline,
            label=label or "Manual snapshot",
        )
        version["total_frames"] = timeline.get("total_frames", 0)\n        count = await self.versions.count({"project_id": oid(project_id)})
        if count > 50:
            oldest = await self.versions.find_many(
                {"project_id": oid(project_id)}, sort=[("version", 1)], limit=count - 50
            )
            for item in oldest:
                await self.versions.delete(item["id"])
        return version

    async def list_versions(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        items = await self.versions.list_project(project_id)\n        for item in items:\n            item["total_frames"] = (item.get("timeline") or {}).get("total_frames", 0)\n        return items

    async def restore_version(self, version_id: str, owner_id: str) -> dict[str, Any]:
        version = await self.versions.get(version_id, owner_id=owner_id)
        if not version:
            raise NotFoundError("Timeline version not found", code="version_not_found")
        project_id = version["project_id"]
        timeline = await self.timelines.by_project(project_id)
        if not timeline:
            raise NotFoundError("Timeline not generated yet", code="timeline_not_found")
        await self.versions.create_version(
            project_id=project_id,
            owner_id=owner_id,
            version=timeline.get("revision", 1),
            timeline=timeline,
            label="Before restore",
        )
        snapshot = version["timeline"]
        tracks = [TimelineTrack.model_validate(track) for track in snapshot.get("tracks", [])]
        parsed = [track.model_dump(mode="json") for track in tracks]
        total = compute_total_frames(tracks)
        await self.timelines.col.update_one(
            {"project_id": oid(project_id)},
            {
                "$set": {
                    "tracks": parsed,
                    "total_frames": total,
                    "fps": snapshot.get("fps", timeline.get("fps", 24)),
                    "width": snapshot.get("width", timeline.get("width")),
                    "height": snapshot.get("height", timeline.get("height")),
                    "aspect_ratio": snapshot.get("aspect_ratio", timeline.get("aspect_ratio")),
                    "revision": timeline.get("revision", 1) + 1,
                    "updated_at": utcnow(),
                }
            },
        )
        await self._sync_shots_from_timeline(
            project_id, owner_id, tracks, int(snapshot.get("fps", 24))
        )
        restored = await self.timelines.by_project(project_id)
        return restored or {}
