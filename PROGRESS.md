# PROGRESS - KINEFRAME AI

Last updated: 2026-12-02

## Environment facts

- Python 3.13.1, Node 24.22.1, npm 12.2.3, FFmpeg/FFprobe 9.1 installed.
- MongoDB running locally at `127.0.0.1:27017`.
- Local Redis is not running outside Docker; Docker Desktop daemon is running. Non-Docker local mode uses in-process fallback; the Docker stack uses real Redis/Celery.
- Windows 11, 32 GB RAM, Ryzen 7 PRO 5850U. CPU-only baseline.

## Phase status

| Phase | Status |
|---|---|
| 0 Architecture and planning | completed |
| 1 Infrastructure foundation | backend core plus verified Docker/Nginx/RustFS/Celery/Redis stack complete |
| 2 Auth and projects | backend complete; React auth/project shell complete |
| 3 Storyboard ingestion and vision | backend complete; React upload/panel review complete |
| 4 AI analysis | backend complete; React analysis view complete |
| 5 Cinematic editor | backend timeline APIs complete; core editor UI and shot inspector complete |
| 6 Rendering engine | MP4 and WebM backend paths verified; render queue/export UI complete |
| 7 Premium UI, demo, i18n | core cinematic UI complete; full i18n and polished demo pending |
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
- Local filesystem storage plus S3/RustFS adapter; authenticated streaming downloads; S3 startup initializes/creates the bucket; missing S3 keys map to `FileNotFoundError`.
- Analysis cache is scoped by `cache_key` and `panel_id`, so repeated identical artwork in a new project still creates a current-panel analysis record and supports camera/duration suggestions.

## Frontend

- React 18 + Vite 5 JavaScript/JSX application under `client/`.
- Tailwind 3 cinematic dark-first design system with light mode, local fonts, fine borders, filmstrip motifs, controlled gradients, and reduced-motion support.
- Radix shadcn-style primitives for dialogs, tabs, and tooltips; Sonner toasts; Lucide icons; React Router; TanStack Query; Zustand; Axios.
- Auth flow with in-memory access token, HttpOnly refresh cookie, CSRF header, session bootstrap, login, registration, and logout.
- Public landing page and private app shell with overview, projects, core cinematic editor, render queue, export library, and settings.
- Core workspace supports authenticated storyboard import, real panel detection jobs, AI analysis, timeline generation, shot inspection/editing, integer-frame playback, camera interpolation, panel review, MP4/WebM render settings, cancellation, progress, and authenticated export downloads.
- Real panel thumbnails are fetched with authentication and rendered through object URLs.
- Frontend unit tests cover camera interpolation, utilities, and landing rendering.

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

```bash
cd client
npm run lint
npm run test
npm run build
```

Results:

- ESLint: passed.
- Vitest: `3 passed` test files, `10 passed` tests.
- Production Vite build: passed. `npm run test` maps to `vitest run`; on npm 12.2.3, `npm run test -- --run` is intercepted by npm and reports an unknown CLI flag, so `npm run test` is the working invocation.

Manual API pipeline smoke:

- Uploaded a synthetic 1600x900 sheet with two panels and inner artwork.
- Detection completed with `Detected 2 panels`; nested rectangle/ellipse candidates were suppressed.
- Analysis completed with `Analyzed 2 panels`; two shot records and a 155-frame timeline were generated.
- Camera and duration suggestions returned `200`.
- Timeline version creation and `/timeline/versions/{id}/restore` returned success.
- Draft MP4 render completed and downloaded as `video/mp4` with `ftyp` magic.
- Draft WebM render completed and downloaded as `video/webm` with EBML magic (`1a 45 df a3`).
- Root and versioned health endpoints return `200`.

## Docker stack

- `docker-compose.yml` defines `nginx`, `client`, `api`, `worker-image`, `worker-ai`, `worker-render`, `mongodb`, `redis`, and `rustfs`.
- Production images: `server/Dockerfile` and `client/Dockerfile`; API runs as non-root with FFmpeg/FFprobe; client builds Vite then serves static assets with Nginx.
- API and workers use `STORAGE_DRIVER=s3`, `S3_ENDPOINT=http://rustfs:9000`, `TASK_MODE=celery`, `REDIS_URL`, `CELERY_BROKER_URL`, and `CELERY_RESULT_BACKEND`.
- Celery queues: `image_processing`, `ai_analysis`, `video_rendering`.
- Persistent volumes: `kineframe-storage`, `mongodb-data`, `redis-data`, `rustfs-data`, `rustfs-logs`.
- Explicit ports: Nginx `${NGINX_HOST_PORT:-8080}:80`, client `${CLIENT_HOST_PORT:-3000}:80`, API `${API_HOST_PORT:-8000}:8000`, MongoDB `${MONGO_HOST_PORT:-27018}:27017`, Redis `${REDIS_HOST_PORT:-6380}:6379`, RustFS `${RUSTFS_HOST_PORT:-9000}:9000`, RustFS console `${RUSTFS_CONSOLE_HOST_PORT:-9001}:9001`; internal ports remain explicit; Celery workers have no host-published port.
- Nginx reverse-proxies `/api`, `/ws`, `/api/v1/ws`, `/health`, `/docs`, and `/openapi.json`; SPA fallback; security headers; dynamic Docker DNS; 52 MiB uploads.
- RustFS image: `rustfs/rustfs:latest`; `/health` healthcheck; RustFS S3 port `9000`, console `9001`.
- MongoDB 7 initializes `kineframe`, creates collections, and creates an app user; application startup also reconciles required indexes and creates the S3 bucket.
- `.env.example`, `.dockerignore`, `Makefile`, `infrastructure/scripts/wait-for-health.sh`, `backup.sh`, `restore.sh`.
- Added `packaging>=24.0` for Celery/Kombu.
- S3 `PutObject` no longer forces `ServerSideEncryption=AES256`, allowing RustFS without KMS; objects remain private in a persistent bucket.

Usage:

```bash
cp .env.example .env
# replace placeholder secrets
docker compose up --build -d
# app: http://localhost:8080
# RustFS console: http://localhost:9001
docker compose ps
docker compose logs -f
docker compose down
```

Verified:

```bash
docker compose config --quiet
docker compose build
docker compose up -d
docker compose exec nginx nginx -t
```

Results:

- `docker compose config` passed.
- All images built successfully.
- All services started; API/client/MongoDB/Redis/RustFS are healthy; Celery worker HTTP healthchecks are disabled because workers expose no HTTP port.
- `GET http://localhost:8080/health/ready` returned `200` with `status=ok`, `database=ok`, `storage=ok`, `redis=ok`.
- Nginx syntax check passed.
- Full container smoke passed against `http://localhost:8080/api/v1`: register, upload, Celery `Detected 2 panels`, Celery `Analyzed 2 panels`, 155-frame timeline, Celery render completed, MP4 download `200`, `video/mp4`, `ftyp`.
- `S3Storage` upload/read works against RustFS.
- Backend Ruff and `7 passed` pytest suite passed after Docker changes.

## Known issues and limitations

- The editor is a functional core, not yet a full Konva Camera Director with drag/resize rectangles, drag-and-drop timeline ordering, splitting, snapping, audio tracks, undo/redo, or keyboard shortcuts.
- Full French/English i18n, public docs pages, render queue WebSocket integration, and frontend E2E tests remain pending.
- Panel detection is heuristic. Nested-frame suppression is tuned for storyboard panels and may reject intentionally nested panel artwork.
- `app/services/analysis.py` still has broad exception fallback and unused state that should be cleaned up.
- The local vision provider can perform blocking generation inside async code; it is optional and lazy but needs an executor.
- Pytest integration records are not cleaned up automatically; they use unique emails in `kineframe_test`.
- No render test runs in the default pytest suite yet. MP4/WebM were validated by manual API smoke and downloaded-file signatures, not FFprobe assertions inside pytest.

## Next steps

1. Expand the core editor toward full Camera Director and multitrack timeline requirements.
2. Add a gated FFprobe render smoke test and clean up test database records.
3. Add production TLS overrides, monitoring profile, CI builds, and hardening checks.
4. Add full i18n, frontend E2E tests, CI, backup/restore docs, and production configuration checks.
