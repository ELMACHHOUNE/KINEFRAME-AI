from __future__ import annotations

import contextlib
import csv
import io
import json
import zipfile
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.core.exceptions import NotFoundError, ValidationError
from app.repositories.content import ExportRepository, TimelineRepository
from app.repositories.projects import (
    AssetRepository,
    PanelRepository,
    ProjectRepository,
    ShotRepository,
)
from app.services.assets import AssetService
from app.storage import get_storage
from app.utils import oid, utcnow


class ExportService:
    def __init__(self) -> None:
        self.projects = ProjectRepository()
        self.assets = AssetRepository()
        self.panels = PanelRepository()
        self.shots = ShotRepository()
        self.timelines = TimelineRepository()
        self.exports = ExportRepository()
        self.storage = get_storage()
        self.asset_service = AssetService()

    def decorate(self, export: dict[str, Any]) -> dict[str, Any]:
        export["download_url"] = f"/api/v1/exports/{export['id']}/download"
        return export

    async def list_project(self, project_id: str, owner_id: str) -> list[dict[str, Any]]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        return [self.decorate(item) for item in await self.exports.list_project(project_id)]

    async def list_owner(self, owner_id: str) -> list[dict[str, Any]]:
        return [self.decorate(item) for item in await self.exports.list_owner(owner_id)]

    async def get(self, export_id: str, owner_id: str) -> dict[str, Any]:
        export = await self.exports.get(export_id, owner_id=owner_id)
        if not export:
            raise NotFoundError("Export not found", code="export_not_found")
        return self.decorate(export)

    async def delete(self, export_id: str, owner_id: str) -> None:
        export = await self.exports.get(export_id, owner_id=owner_id)
        if not export:
            raise NotFoundError("Export not found", code="export_not_found")
        asset = await self.assets.get(export["asset_id"], owner_id=owner_id)
        if asset:
            with contextlib.suppress(Exception):
                await self.storage.delete(asset["storage_key"])
            await self.assets.delete(asset["id"], owner_id=owner_id)
        await self.exports.delete(export_id, owner_id=owner_id)

    async def create(
        self, project_id: str, owner_id: str, kind: str
    ) -> dict[str, Any]:
        project = await self.projects.get(project_id, owner_id=owner_id)
        if not project:
            raise NotFoundError("Project not found", code="project_not_found")
        timeline = await self.timelines.by_project(project_id)
        if not timeline:
            raise NotFoundError("Generate a timeline first", code="timeline_not_found")
        panels = await self.panels.list_project(project_id)
        shots = await self.shots.list_project(project_id)
        title = project.get("title", "Kineframe project")
        if kind == "timeline_json":
            data, filename, content_type = await self._timeline_json(project, timeline)
        elif kind == "shot_list_csv":
            data, filename, content_type = self._shot_list_csv(project, shots)
        elif kind == "camera_report":
            data, filename, content_type = self._camera_report(project, shots)
        elif kind == "analysis_report":
            data, filename, content_type = await self._analysis_report(project, panels)
        elif kind == "contact_sheet":
            data, filename, content_type = await self._contact_sheet(project, panels)
        elif kind == "pdf_report":
            data, filename, content_type = await self._pdf_report(project, panels, shots, timeline)
        elif kind == "zip_package":
            data, filename, content_type = await self._zip_package(project, panels, shots, timeline)
        elif kind == "srt":
            data, filename, content_type = self._srt(timeline)
        else:
            raise ValidationError("Unsupported export kind", code="unsupported_export")
        asset = await self.asset_service.store_bytes(
            owner_id=owner_id,
            project_id=project_id,
            kind="export",
            filename=filename,
            data=data,
            content_type=content_type,
            metadata={"export_kind": kind, "project_title": title},
        )
        export = await self.exports.create_export(
            {
                "project_id": oid(project_id),
                "owner_id": oid(owner_id),
                "render_job_id": None,
                "asset_id": oid(asset["id"]),
                "thumbnail_asset_id": None,
                "kind": kind,
                "filename": filename,
                "size_bytes": len(data),
                "duration_seconds": None,
                "width": None,
                "height": None,
                "fps": timeline.get("fps"),
                "metadata": {"export_kind": kind},
                "created_at": utcnow(),
                "updated_at": utcnow(),
            }
        )
        return self.decorate(export)

    async def _timeline_json(self, project: dict[str, Any], timeline: dict[str, Any]):
        payload = {
            "project": {"id": project["id"], "title": project["title"]},
            "timeline": {key: value for key, value in timeline.items() if key != "_id"},
        }
        return (
            json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode(),
            "timeline.json",
            "application/json",
        )

    def _shot_list_csv(self, project: dict[str, Any], shots: list[dict[str, Any]]):
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "Shot",
                "Description",
                "Shot size",
                "Camera angle",
                "Camera movement",
                "Duration (frames)",
                "Duration (seconds)",
                "Transition",
                "Narrative purpose",
                "Review status",
            ]
        )
        fps = 24
        for shot in shots:
            fps = 24
            writer.writerow(
                [
                    shot["name"],
                    shot.get("description", ""),
                    shot["shot_size"],
                    shot["camera_angle"],
                    shot.get("camera_movement", ""),
                    shot["duration_frames"],
                    round(shot["duration_frames"] / fps, 2),
                    (shot.get("transition_out") or {}).get("type", "cut"),
                    shot.get("narrative_purpose", ""),
                    shot.get("review_status", ""),
                ]
            )
        _ = project
        return output.getvalue().encode("utf-8-sig"), "shot-list.csv", "text/csv"

    def _camera_report(self, project: dict[str, Any], shots: list[dict[str, Any]]):
        lines = [f"# Camera movement report — {project['title']}", ""]
        for shot in shots:
            keyframes = shot.get("camera_keyframes") or []
            lines.append(f"## {shot['name']}")
            lines.append(f"- Movement: {shot.get('camera_movement', 'static')}")
            lines.append(f"- Shot size: {shot['shot_size']}")
            lines.append(f"- Camera angle: {shot['camera_angle']}")
            for keyframe in keyframes:
                position = keyframe.get("position", {})
                lines.append(
                    f"- Frame {keyframe.get('time_frames', 0)}: position "
                    f"({position.get('x', 0.5):.3f}, {position.get('y', 0.5):.3f}), "
                    f"scale {keyframe.get('scale', 1.0):.3f}, rotation {keyframe.get('rotation', 0)}°"
                )
            lines.append(
                f"- Transition out: {(shot.get('transition_out') or {}).get('type', 'cut')}"
            )
            lines.append("")
        lines.append(
            "Note: dolly effects are simulated 2D camera moves, not reconstructed 3D camera motion."
        )
        return "\n".join(lines).encode(), "camera-report.md", "text/markdown"

    async def _analysis_report(self, project: dict[str, Any], panels: list[dict[str, Any]]):
        from app.repositories.content import AnalysisRepository

        analyses = await AnalysisRepository().list_project(project_id=project["id"])
        payload = {
            "project": {"id": project["id"], "title": project["title"]},
            "provider_note": (
                "Analysis results are suggestions from the configured provider. "
                "Review before production use."
            ),
            "analyses": [
                {
                    "panel_id": analysis["panel_id"],
                    "provider": analysis["provider"],
                    "model": analysis["model_id"],
                    "result": analysis["result"],
                }
                for analysis in analyses
            ],
        }
        return (
            json.dumps(payload, indent=2, ensure_ascii=False, default=str).encode(),
            "analysis-report.json",
            "application/json",
        )

    async def _contact_sheet(self, project: dict[str, Any], panels: list[dict[str, Any]]):
        if not panels:
            raise ValidationError("No panels available")
        columns = 3
        cell_width = 480
        cell_height = 300
        margin = 24
        rows = (len(panels) + columns - 1) // columns
        width = columns * cell_width + (columns + 1) * margin
        height = rows * cell_height + (rows + 1) * margin
        sheet = Image.new("RGB", (width, height), (14, 14, 18))
        draw = ImageDraw.Draw(sheet)
        try:
            font = ImageFont.truetype("arial.ttf", 20)
        except OSError:
            font = ImageFont.load_default()
        for index, panel in enumerate(panels):
            asset = await self.assets.get(panel["asset_id"], owner_id=project["owner_id"])
            if not asset:
                continue
            data = await self.storage.read_bytes(asset["storage_key"])
            image = Image.open(io.BytesIO(data)).convert("RGB")
            image.thumbnail((cell_width, cell_height - 34))
            col = index % columns
            row = index // columns
            x = margin + col * (cell_width + margin)
            y = margin + row * (cell_height + margin)
            sheet.paste(image, (x + (cell_width - image.width) // 2, y + 30))
            draw.text((x, y), f"Panel {index + 1:02d}", fill=(240, 240, 245), font=font)
        buffer = io.BytesIO()
        sheet.save(buffer, format="PNG")
        _ = project
        return buffer.getvalue(), "storyboard-contact-sheet.png", "image/png"

    async def _pdf_report(
        self,
        project: dict[str, Any],
        panels: list[dict[str, Any]],
        shots: list[dict[str, Any]],
        timeline: dict[str, Any],
    ):
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen import canvas

        buffer = io.BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4)
        width, height = A4
        pdf.setTitle(f"{project['title']} — Storyboard report")
        pdf.setFont("Helvetica-Bold", 18)
        pdf.drawString(42, height - 56, project["title"][:70])
        pdf.setFont("Helvetica", 10)
        fps = int(timeline.get("fps", 24))
        total_seconds = timeline.get("total_frames", 0) / max(1, fps)
        pdf.drawString(
            42,
            height - 74,
            f"KINÉFRAME AI · {len(panels)} panels · {len(shots)} shots · "
            f"total {total_seconds:.2f}s · {fps} fps",
        )
        y = height - 100
        for index, (panel, shot) in enumerate(zip(panels, shots, strict=False)):
            if y < 220:
                pdf.showPage()
                y = height - 60
            asset = await self.assets.get(panel["asset_id"], owner_id=project["owner_id"])
            if asset:
                data = await self.storage.read_bytes(asset["storage_key"])
                image = Image.open(io.BytesIO(data)).convert("RGB")
                target_width = 220
                target_height = int(target_width * image.height / image.width)
                image.thumbnail((target_width, 160))
                reader = ImageReader(image)
                pdf.drawImage(reader, 42, y - 150, width=target_width, height=min(150, target_height))
            pdf.setFont("Helvetica-Bold", 11)
            pdf.drawString(286, y - 18, f"{index + 1:02d} · {shot.get('name', 'Shot')}")
            pdf.setFont("Helvetica", 9)
            details = [
                f"Shot size: {shot.get('shot_size', '')}",
                f"Angle: {shot.get('camera_angle', '')}",
                f"Movement: {shot.get('camera_movement', '')}",
                f"Duration: {shot.get('duration_frames', 0) / fps:.2f}s "
                f"({shot.get('duration_frames', 0)} frames)",
                f"Transition out: {(shot.get('transition_out') or {}).get('type', 'cut')}",
            ]
            for offset, line in enumerate(details):
                pdf.drawString(286, y - 35 - offset * 13, line)
            description = (shot.get("description") or "")[:110]
            pdf.drawString(286, y - 35 - len(details) * 13, description)
            y -= 178
        pdf.setFont("Helvetica-Oblique", 8)
        pdf.drawString(42, 30, "Generated by KINÉFRAME AI from real project data.")
        pdf.save()
        return buffer.getvalue(), "storyboard-report.pdf", "application/pdf"

    async def _zip_package(
        self,
        project: dict[str, Any],
        panels: list[dict[str, Any]],
        shots: list[dict[str, Any]],
        timeline: dict[str, Any],
    ):
        buffer = io.BytesIO()
        timeline_data, _, _ = await self._timeline_json(project, timeline)
        csv_data, _, _ = self._shot_list_csv(project, shots)
        camera_data, _, _ = self._camera_report(project, shots)
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("project/timeline.json", timeline_data)
            archive.writestr("project/shot-list.csv", csv_data)
            archive.writestr("project/camera-report.md", camera_data)
            for index, panel in enumerate(panels):
                asset = await self.assets.get(panel["asset_id"], owner_id=project["owner_id"])
                if not asset:
                    continue
                data = await self.storage.read_bytes(asset["storage_key"])
                extension = asset["filename"].rsplit(".", 1)[-1]
                archive.writestr(f"panels/panel-{index + 1:02d}.{extension}", data)
        return buffer.getvalue(), "kineframe-project.zip", "application/zip"

    def _srt(self, timeline: dict[str, Any]):
        fps = int(timeline.get("fps", 24))
        entries = []
        for track in timeline.get("tracks", []):
            if track.get("type") != "caption":
                continue
            for clip in track.get("clips", []):
                text = (clip.get("text") or "").strip()
                if not text:
                    continue
                start = int(clip.get("start_frame", 0))
                end = start + int(clip.get("duration_frames", 1))
                entries.append((start, end, text))
        if not entries:
            raise ValidationError("Timeline has no captions to export", code="no_captions")
        entries.sort()

        def stamp(frames: int) -> str:
            seconds = frames / max(1, fps)
            hours, remainder = divmod(seconds, 3600)
            minutes, secs = divmod(remainder, 60)
            millis = int((secs - int(secs)) * 1000)
            return f"{int(hours):02d}:{int(minutes):02d}:{int(secs):02d},{millis:03d}"

        lines = []
        for index, (start, end, text) in enumerate(entries, start=1):
            lines.extend([str(index), f"{stamp(start)} --> {stamp(end)}", text, ""])
        return "\n".join(lines).encode("utf-8"), "captions.srt", "application/x-subrip"
