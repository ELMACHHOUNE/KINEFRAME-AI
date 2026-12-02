# PROGRESS - KINEFRAME AI

Last updated: 2026-12-02

## Environment facts

- Python 3.13.1, Node 24.22.1, npm 11.19.1, FFmpeg/FFprobe 9.1 installed.
- MongoDB running locally at `127.0.0.1:27017`.
- Redis not running; Docker Desktop daemon not running. The backend uses the in-process task/event fallback locally.
- Windows 11, 32 GB RAM, Ryzen 7 PRO 5850U. CPU-only baseline.

## Phase status

| Phase | Status |
|---|---|
| 0 Architecture and planning | completed |
| 1 Infrastructure foundation | backend core and local storage complete; Docker/Nginx/MinIO unverified |
| 2 Auth and projects | backend complete; frontend pending |
| 3 Storyboard ingestion and vision | backend complete; frontend pending |
| 4 AI analysis | backend complete; frontend pending |
| 5 Cinematic editor | backend timeline APIs complete; editor UI pending |
| 6 Rendering engine | MP4 and WebM backend paths verified; render UI pending |
| 7 Premium UI, demo, i18n | pending |
| 8 Production readiness | partial: security and tests started; CI/docs/backups pending |
| 9 Final validation | pending |

## Implemented backend

- FastAPI modular monolith with versioned `/api/v1` API, structured errors, request IDs, security headers, CORS, rate limits, and OpenAPI docs.
- MongoDB repositories for users, refresh tokens, password resets, projects, storyboards, assets, panels, analyses, shots, timelines, versions, jobs, notifications, and exports.
- Auth with Argon2id passwords, short-lived JWT access tokens, rotating refresh-token hashes, HttpOnly cookies, CSRF checks, and password reset through the development mail sink.
- Project CRUD, dashboard aggregates, duplicate/delete with ownership checks and scoped storage cleanup.
- Storyboard upload for images/PDF with validation, thumbnails, panel detection, manual correction, reorder, and reading-order utilities.
- OpenCV contour panel detection with nested-artwork suppression; synthetic two-panel sheets now resolve to two panels.
- Real rule-based cinematography analysis with cached structured output, shot generation, camera/duration suggestions, and deterministic timeline generation.
- Timeline editing APIs, timeline versions, version restore, AI Director proposals, scene markers, and optimistic concurrency.
- Timeline-authoritative FFmpeg rendering: camera interpolation, transitions, audio, captions, MP4 and WebM muxing, persistent jobs, cancellation, retries, idempotency, and FFprobe validation.
- Export reports: timeline JSON, shot CSV, camera report, analysis report, contact sheet, PDF report, ZIP package, and SRT.
- Demo project service with real seeded panels, shots, timeline, and assets.
- Local filesystem storage plus S3/MinIO adapter; authenticated streaming downloads.

## Verification executed

```bash
cd server
python -m ruff check app tests
python -m pytest -q
```

Results:

- Ruff: passed.
- Pytest: `7 passed` (unit tests for detection/timeline/analysis fields and one real MongoDB API pipeline test).
- Test runs set `MONGODB_DATABASE=kineframe_test`, `TASK_MODE=inline`, and a temporary local storage directory.

Manual API pipeline smoke:

- Uploaded a synthetic 1600x900 sheet with two panels and inner artwork.
- Detection completed with `Detected 2 panels`; nested rectangle/ellipse candidates were suppressed.
- Analysis completed with `Analyzed 2 panels`; two shot records and a 155-frame timeline were generated.
- Camera and duration suggestions returned `200`.
- Timeline version creation and `/timeline/versions/{id}/restore` returned success.
- Draft MP4 render completed and downloaded as `video/mp4` with `ftyp` magic.
- Draft WebM render completed and downloaded as `video/webm` with EBML magic (`1a 45 df a3`).
- Root and versioned health endpoints return `200`.

## Known issues and limitations

- Frontend is still an empty scaffold; no user-facing application exists yet.
- Docker, Nginx, MinIO, Celery, and Redis-backed cross-process behavior are unverified because Docker/Redis are unavailable locally.
- Panel detection is heuristic. Nested-frame suppression is tuned for storyboard panels and may reject intentionally nested panel artwork.
- `app/services/analysis.py` still has broad exception fallback and unused state that should be cleaned up.
- The local vision provider can perform blocking generation inside async code; it is optional and lazy but needs an executor.
- Pytest integration records are not cleaned up automatically; they use unique emails in `kineframe_test`.
- No render test runs in the default pytest suite yet. MP4/WebM were validated by manual API smoke and downloaded-file signatures, not FFprobe assertions inside pytest.

## Next steps

1. Scaffold the React/Vite/Tailwind frontend and implement the upload -> detect -> analyze -> timeline -> render -> download slice.
2. Add a gated FFprobe render smoke test and clean up test database records.
3. Verify Docker Compose, Nginx, MinIO, and Redis/Celery when the Docker daemon is available.
4. Add frontend unit/E2E tests, CI, backup/restore docs, and production configuration checks.
