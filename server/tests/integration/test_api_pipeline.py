from __future__ import annotations

import io
import socket
import time
import uuid
from urllib.parse import urlparse

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.core.config import settings
from app.main import app


def mongodb_available() -> bool:
    parsed = urlparse(settings.mongodb_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 27017
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


pytestmark = pytest.mark.skipif(not mongodb_available(), reason="MongoDB is not available")


def storyboard_bytes() -> bytes:
    image = Image.new("RGB", (1600, 900), "white")
    draw = ImageDraw.Draw(image)
    for x, y in [(60, 100), (840, 100)]:
        width = height = 700
        draw.rectangle([x, y, x + width, y + height], outline="black", width=9)
        draw.rectangle([x + 50, y + 50, x + width - 50, y + height - 50], outline="black", width=4)
        draw.ellipse([x + 240, y + 210, x + 460, y + 430], outline="black", width=6)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def poll_job(client: TestClient, job_id: str, headers: dict, timeout: int = 120) -> dict:
    deadline = time.time() + timeout
    job: dict = {}
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}", headers=headers).json()
        if job.get("status") in {"completed", "failed", "cancelled"}:
            return job
        time.sleep(0.5)
    return job


def test_real_upload_detection_analysis_timeline_and_suggestions() -> None:
    email = f"test-{uuid.uuid4().hex[:12]}@example.com"
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"name": "Pipeline Test", "email": email, "password": "Password123"},
        )
        assert registered.status_code == 201
        headers = {"Authorization": f"Bearer {registered.json()['access_token']}"}

        project = client.post(
            "/api/v1/projects",
            headers=headers,
            json={"title": "Integration Pipeline", "description": "real service path"},
        )
        assert project.status_code == 201
        project_id = project.json()["id"]

        asset = client.post(
            f"/api/v1/projects/{project_id}/assets/upload",
            headers=headers,
            files={"file": ("reference.png", storyboard_bytes(), "image/png")},
            data={"kind": "image"},
        )
        assert asset.status_code == 201
        listed_assets = client.get(f"/api/v1/projects/{project_id}/assets", headers=headers)
        assert listed_assets.status_code == 200
        assert asset.json()["id"] in {item["id"] for item in listed_assets.json()["items"]}

        upload = client.post(
            f"/api/v1/projects/{project_id}/storyboards/upload",
            headers=headers,
            files=[("files", ("sheet.png", storyboard_bytes(), "image/png"))],
            data={"mode": "multi", "auto_detect": "false"},
        )
        assert upload.status_code == 201
        storyboard_id = upload.json()["items"][0]["id"]

        detection = client.post(f"/api/v1/storyboards/{storyboard_id}/detect-panels", headers=headers)
        assert detection.status_code == 202
        detection_job = poll_job(client, detection.json()["job_id"], headers)
        assert detection_job["status"] == "completed", detection_job
        assert "2 panels" in detection_job["message"]

        panels = client.get(f"/api/v1/projects/{project_id}/panels", headers=headers).json()
        assert panels["total"] == 2

        analysis = client.post(f"/api/v1/projects/{project_id}/analyze", headers=headers)
        assert analysis.status_code == 202
        analysis_job = poll_job(client, analysis.json()["job_id"], headers)
        assert analysis_job["status"] == "completed", analysis_job

        shots = client.get(f"/api/v1/projects/{project_id}/shots", headers=headers).json()
        assert len(shots) == 2
        shot_id = shots[0]["id"]

        camera = client.post(f"/api/v1/shots/{shot_id}/suggest-camera", headers=headers)
        assert camera.status_code == 200
        assert camera.json()["camera_movement"]["type"] in {
            "static", "pan_left", "pan_right", "tilt_up", "tilt_down", "zoom_in", "zoom_out",
            "dolly_in", "dolly_out", "tracking", "vertical", "handheld", "custom",
        }

        duration = client.post(f"/api/v1/shots/{shot_id}/suggest-duration", headers=headers)
        assert duration.status_code == 200
        assert duration.json()["duration_frames"] >= 6
        assert duration.json()["fps"] == 24

        timeline = client.post(f"/api/v1/projects/{project_id}/generate-timeline", headers=headers)
        assert timeline.status_code == 200
        assert timeline.json()["total_frames"] > 0
        assert len(timeline.json()["timeline"]["tracks"][0]["clips"]) == 2

        version = client.post(f"/api/v1/projects/{project_id}/timeline/versions", headers=headers)
        assert version.status_code == 201
        restored = client.post(f"/api/v1/timeline/versions/{version.json()['id']}/restore", headers=headers)
        assert restored.status_code == 200

        assert client.get("/api/v1/ai/capabilities", headers=headers).status_code == 200
        assert client.get("/api/v1/health/live").status_code == 200
        assert client.get("/health/live").status_code == 200
