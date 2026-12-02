# KINEFRAME AI

**From Sketch to Motion.** KINEFRAME AI turns hand-drawn storyboard artwork into real, editable cinematic animatics.

Repository: https://github.com/ELMACHHOUNE/KINEFRAME-AI

KINEFRAME AI is not a static mockup. Storyboards are uploaded to real object storage, panels are detected and extracted as separate assets, cinematography analysis produces structured recommendations, an integer-frame timeline is generated and editable, and a deterministic FFmpeg pipeline renders downloadable MP4 or WebM output. Original artwork is preserved; animation, camera, timing, transitions, and audio live in separate editable layers.

## Table of contents

1. [What it does](#what-it-does)
2. [Technology stack](#technology-stack)
3. [Architecture](#architecture)
4. [Quick start with Docker](#quick-start-with-docker)
5. [Ports and URLs](#ports-and-urls)
6. [Environment variables](#environment-variables)
7. [Run locally without Docker](#run-locally-without-docker)
8. [Use the application step by step](#use-the-application-step-by-step)
9. [API overview](#api-overview)
10. [Data and storage model](#data-and-storage-model)
11. [Rendering and exports](#rendering-and-exports)
12. [Testing, linting, and validation](#testing-linting-and-validation)
13. [Backups and restore](#backups-and-restore)
14. [Security notes](#security-notes)
15. [Project structure](#project-structure)
16. [Operational commands](#operational-commands)
17. [Current status and known limitations](#current-status-and-known-limitations)
18. [Troubleshooting](#troubleshooting)

## What it does

- Upload JPG, JPEG, PNG, WEBP storyboards and multi-page PDFs.
- Validate file signatures, size, dimensions, PDF page counts, and apply safe image processing.
- Detect storyboard panels with OpenCV contour/edge logic, suppress nested artwork, extract panels and thumbnails.
- Build left-to-right/top-to-bottom reading order; support manual panel creation, correction, deletion, and reorder.
- Analyze each panel for observed details and cinematic recommendations: shot size, camera angle, composition, narrative purpose, duration, camera movement, transition, confidence, uncertainty, and review flags.
- Keep observations separate from AI recommendations; allow accept, reject, or modify review states.
- Generate a timeline-authoritative shot list with integer frame timing.
- Edit shot name, shot size, camera angle, duration, movement, transition, notes, and review state.
- Preserve original source artwork; animate separately with safe-area/camera transforms.
- Save timeline versions, restore versions, edit shots, and use AI Director proposals.
- Render real animatics with FFmpeg and FFprobe validation.
- Produce MP4 and WebM outputs and production deliverables.
- Manage render jobs with persistent status, stage progress, cancellation acknowledgement, retry, and idempotency.
- Store media in private local filesystem storage or an S3-compatible object store.
- Provide a real seeded demo project; no fake AI or fake render progress.

## Technology stack

### Frontend

Current implementation, under `client/`:

- React 18, JavaScript/JSX only, no TypeScript source.
- Vite 5.
- Tailwind CSS 3 with cinematic dark-first design tokens and light mode.
- Radix primitives with shadcn-style wrappers.
- React Router 6.
- TanStack Query.
- Zustand.
- Axios.
- Sonner toasts.
- Lucide icons.
- Motion package is available; CSS transitions and reduced-motion preferences are used without requiring heavy animation in the editor.
- Vitest and Testing Library.
- Locally hosted font packages: Space Grotesk, Inter, JetBrains Mono.

Allowed but not fully implemented in the current core editor: React Konva/Konva, dnd-kit, Wavesurfer.js, full i18next localization, Playwright E2E, full multitrack audio editing. See `PROGRESS.md` for actual status.

### Backend

Current implementation, under `server/`:

- Python 3.12 or 3.13; verified locally on 3.13.1.
- FastAPI.
- Pydantic v2 and pydantic-settings.
- Uvicorn.
- Official PyMongo `AsyncMongoClient`.
- MongoDB 7 authoritative database.
- Redis 7 transient cache, queue, event, and rate-limit layer; not permanent truth.
- Celery workers with separate queues; in-process asyncio fallback when `TASK_MODE=auto` or `inline` and no Redis is available.
- WebSockets with in-memory or Redis-backed event fanout.
- Pillow, OpenCV headless, NumPy.
- pypdfium2 for PDFs.
- FFmpeg and FFprobe via argument arrays, never shell string concatenation.
- PyJWT and Argon2id.
- Boto3 for S3-compatible object storage.
- RustFS in Docker as S3-compatible private object storage.
- ReportLab for PDF production reports.
- `packaging`, `python-dateutil`, `aiofiles`, `python-multipart`, `email-validator`.
- Ruff and pytest.
- Optional lazy local AI with PyTorch/Transformers; optional consent-gated cloud provider; CPU-compatible rule-based baseline is the default.

### Infrastructure

- Docker multi-stage images for API/workers and Vite/Nginx client.
- Docker Compose.
- Nginx reverse proxy with SPA fallback, WebSocket proxying, security headers, upload limits, dynamic Docker DNS.
- MongoDB 7.
- Redis 7.
- RustFS S3-compatible object storage with console.
- Celery worker services.
- Local filesystem fallback for non-Docker development.
- Named Docker volumes.
- Makefile and backup/restore scripts.

## Architecture

```text
Browser
  React + Vite client
  -> Nginx
     -> FastAPI /api/v1
        -> MongoDB (authoritative metadata)
        -> Redis (transient events, queue, cache, rate limits)
        -> Object storage (originals, panels, thumbnails, exports)
        -> Celery image/analysis/render workers
        -> FFmpeg/FFprobe
     -> WebSocket /ws + /api/v1/ws
```

Important invariants:

- MongoDB is authoritative for users, projects, panels, shots, timelines, jobs, exports, notifications, and sessions.
- Redis is never permanent truth.
- Media is not stored in MongoDB.
- Storage keys are server-generated.
- Downloads are authenticated or short-lived signed; original files are never publicly exposed.
- Ownership checks are explicit for every resource.
- The timeline is the single authoritative representation used by preview and export.
- Timeline timing is integer frames; conversion happens at API/UI boundaries.
- Expensive work runs in workers, not HTTP handlers.
- FFmpeg is invoked with argument arrays.
- Cancellation is acknowledged before a job becomes `cancelled`.
- Render/detection retries are bounded and idempotent.
- Project deletion cascades only project-scoped storage keys.

## Quick start with Docker

### Prerequisites

- Git.
- Docker Engine 20.10+ with Docker Compose v2. `docker compose version`.
- No local MongoDB, Redis, RustFS, Python, or Node installation is required.
- Free host ports `8080`, `3000`, `8000`, `27018`, `6380`, `9000`, and `9001`, or override `NGINX_HOST_PORT`, `CLIENT_HOST_PORT`, `API_HOST_PORT`, `MONGO_HOST_PORT`, `REDIS_HOST_PORT`, `RUSTFS_HOST_PORT`, and `RUSTFS_CONSOLE_HOST_PORT` in `.env`.
- Adequate disk for images, generated media, MongoDB, Redis, and object storage.

### Steps

1. Clone the repository:

```bash
git clone https://github.com/ELMACHHOUNE/KINEFRAME-AI.git
cd KINEFRAME-AI
```

2. Create local environment file:

```bash
cp .env.example .env
```

3. Replace every placeholder secret in `.env`:

```text
JWT_SECRET=replace-with-32-plus-random-characters
MONGO_ROOT_PASSWORD=replace-with-strong-mongo-root-password
MONGO_APP_PASSWORD=replace-with-strong-mongo-app-password
RUSTFS_ACCESS_KEY=replace-with-strong-rustfs-access-key
RUSTFS_SECRET_KEY=replace-with-strong-rustfs-password
```

Do not commit `.env`. Do not use `rustfsadmin`, `kineframe`, `minioadmin`, `Password123`, or other well-known values in production.

4. Build and start all services:

```bash
docker compose up --build -d
```

5. Check service health:

```bash
docker compose ps
docker compose logs -f
curl -fsS http://localhost:8080/health/live
curl -fsS http://localhost:8080/health/ready
curl -fsS http://localhost:9000/health
```

`docker compose ps` should show `kineframe-api`, `kineframe-client`, `kineframe-nginx`, `kineframe-mongodb`, `kineframe-redis`, and `kineframe-rustfs` healthy. Celery worker services run without an HTTP healthcheck because they expose no HTTP server and have no host-published port.

6. Open the application:

```text
App (Nginx):         http://localhost:8080
Client direct:       http://localhost:3000
API direct:          http://localhost:8000
API (Nginx):         http://localhost:8080/api/v1
OpenAPI docs:        http://localhost:8080/api/docs
Health live:         http://localhost:8080/health/live
Health ready:        http://localhost:8080/health/ready
RustFS S3 endpoint:  http://localhost:9000
RustFS console:      http://localhost:9001
```

7. Stop services:

```bash
docker compose down
```

Persistent data remains in named volumes. To stop and delete all test data/volumes:

```bash
docker compose down -v
```

`down -v` permanently removes MongoDB, Redis, RustFS, object-storage, and render-cache volumes. Do not use it with production data.

### What the Docker stack runs

```text
kineframe-nginx          Nginx reverse proxy; host :8080 -> container :80
kineframe-client         Built React app served by Nginx; host :3000 -> container :80
kineframe-api            FastAPI; host :8000 -> container :8000; also inside network :8000
kineframe-worker-image   Celery image_processing queue
kineframe-worker-ai      Celery ai_analysis queue
kineframe-worker-render  Celery video_rendering queue
kineframe-mongodb        MongoDB 7; host :27018 -> internal :27017
kineframe-redis          Redis 7; host :6380 -> internal :6379
kineframe-rustfs         RustFS; host :9000 S3, host :9001 console; internal :9000/:9001
```

The API and all workers use:

```text
STORAGE_DRIVER=s3
S3_ENDPOINT=http://rustfs:9000
S3_BUCKET=kineframe-media
TASK_MODE=celery
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/1
```

On API startup, `init_storage()` creates or verifies the RustFS/S3 bucket. `ensure_indexes()` reconciles required MongoDB indexes.

## Ports and URLs

| Service | Internal | Host | Notes |
|---|---:|---:|---|
| Web app | `80` | `8080` | Nginx + React SPA |
| Client direct | `80` | `3000` | Built React app inside `kineframe-client`; usually use `8080` |
| API direct | `8000` | `8000` | FastAPI; `API_HOST_PORT` |
| API via Nginx | `8000` | `8080/api` | `/api` proxy |
| API versioned | `8000` | `http://localhost:8080/api/v1` | Nginx `/api` proxy |
| OpenAPI | `8000` | `http://localhost:8080/api/docs` | `/openapi.json` proxied |
| WebSocket `/ws` | `8000` | `ws://localhost:8080/ws` | Nginx upgrade proxy |
| WebSocket `/api/v1/ws` | `8000` | `ws://localhost:8080/api/v1/ws` | Nginx upgrade proxy |
| Root live health | `8000` | `http://localhost:8080/health/live` | `/health/live` proxy |
| Root ready health | `8000` | `http://localhost:8080/health/ready` | `/health/ready` proxy |
| Versioned health | `8000` | `http://localhost:8080/api/v1/health/*` | Also available |
| MongoDB | `27017` | `27018` | `MONGO_HOST_PORT`; app uses internal `mongodb:27017`; also `docker compose exec mongodb mongosh` |
| Redis | `6379` | `6380` | `REDIS_HOST_PORT`; app uses internal `redis:6379`; also `docker compose exec redis redis-cli` |
| RustFS S3 | `9000` | `9000` | S3-compatible API |
| RustFS console | `9001` | `9001` | Object-storage UI |

Non-Docker local development uses Vite on `5173` and FastAPI on `8000`; Vite proxies `/api` and `/ws` to `http://127.0.0.1:8000`.

## Environment variables

Copy `.env.example` to `.env`. These variables are used by Compose. Never commit real secrets.

| Variable | Default/example | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `development`, `test`, or `production`; production validation enabled |
| `APP_PUBLIC_URL` | `http://localhost:8080` | Public app origin |
| `CORS_ORIGINS` | `http://localhost:8080,http://localhost` | Comma-separated allowed origins; no `*` in production |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `JWT_SECRET` | required placeholder | HS256 secret; production requires strong 32+ characters |
| `COOKIE_SECURE` | `false` | `true` in production HTTPS |
| `MONGO_ROOT_USERNAME` | `admin` | MongoDB root user for init |
| `MONGO_ROOT_PASSWORD` | required placeholder | MongoDB root password |
| `MONGO_APP_USERNAME` | `kineframe` | Application MongoDB user |
| `MONGO_APP_PASSWORD` | required placeholder | Application MongoDB password |
| `MONGO_INITDB_DATABASE` | `kineframe` | Database name |
| `RUSTFS_ACCESS_KEY` | required placeholder | RustFS access key |
| `RUSTFS_SECRET_KEY` | required placeholder | RustFS secret key |
| `RUSTFS_OBS_LOGGER_LEVEL` | `error` | RustFS log level |
| `S3_BUCKET` | `kineframe-media` | Object-storage bucket |
| `S3_REGION` | `us-east-1` | S3 region |
| `AI_PROVIDER` | `rule_based` | `rule_based`, `local`, or `cloud` |
| `AI_REMOTE_PROCESSING_ENABLED` | `false` | Require explicit consent for remote artwork processing |
| `MAX_UPLOAD_SIZE_MB` | `50` | Upload limit |
| `MAX_PDF_PAGES` | `30` | PDF page limit |
| `MAX_IMAGE_PIXELS` | `60000000` | Image pixel safety limit |
| `MAX_RENDER_DURATION_SECONDS` | `300` | Render duration cap |
| `RENDER_TIMEOUT_SECONDS` | `900` | FFmpeg/job timeout |
| `NGINX_HOST_PORT` | `8080` | Host port for Nginx |
| `CLIENT_HOST_PORT` | `3000` | Host port for direct client container access |
| `API_HOST_PORT` | `8000` | Host port for direct FastAPI access |
| `MONGO_HOST_PORT` | `27018` | Host port mapped to MongoDB `27017` |
| `REDIS_HOST_PORT` | `6380` | Host port mapped to Redis `6379` |
| `RUSTFS_HOST_PORT` | `9000` | Host port for RustFS S3 |
| `RUSTFS_CONSOLE_HOST_PORT` | `9001` | Host port for RustFS console |

The backend also reads standard `MONGODB_URL`, `MONGODB_DATABASE`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `TASK_MODE`, `STORAGE_DRIVER`, `LOCAL_STORAGE_PATH`, `S3_ENDPOINT`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION`, `S3_BUCKET`, `FFMPEG_BINARY`, `FFPROBE_BINARY`, `AI_*`, and `JWT_*` variables when running outside Compose. See `server/app/core/config.py`.

## Run locally without Docker

### Backend prerequisites

- Python 3.12 or 3.13.
- MongoDB 7 reachable at `mongodb://127.0.0.1:27017`.
- FFmpeg and FFprobe on `PATH`.
- Redis optional; local mode falls back to in-process processing when unavailable.
- RustFS/S3 optional; local filesystem storage works by default.

### Backend steps

```bash
cd server
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
cp ../.env.example ../.env
# edit .env: local development does not require Docker-only values
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Suggested non-Docker environment:

```text
APP_ENV=development
MONGODB_URL=mongodb://127.0.0.1:27017
MONGODB_DATABASE=kineframe
REDIS_URL=redis://127.0.0.1:6379/0
TASK_MODE=auto
STORAGE_DRIVER=local
LOCAL_STORAGE_PATH=./storage
FFMPEG_BINARY=ffmpeg
FFPROBE_BINARY=ffprobe
JWT_SECRET=replace-with-32-plus-random-characters
```

For no Redis, use `TASK_MODE=auto` or `TASK_MODE=inline`. For production workers, use `TASK_MODE=celery` plus Redis.

Run a standalone Celery worker locally:

```bash
python -m celery -A app.workers.celery_app.celery worker --loglevel=info -Q image_processing,ai_analysis,video_rendering
```

### Frontend prerequisites

- Node.js 24 recommended; current package targets a Vite 5 JavaScript toolchain.
- npm 11+; verified npm 12 locally.

```bash
cd client
npm ci
npm run dev
```

Open `http://localhost:5173`. The Vite proxy sends `/api` to `http://127.0.0.1:8000` and `/ws` to `ws://127.0.0.1:8000`.

## Use the application step by step

1. **Create an account** at `/register`, or sign in at `/login`.
2. **Create a project** from the dashboard/projects page. Choose title, description, aspect ratio, pacing, and optional seeded demo content.
3. **Open the project** `/app/projects/{project_id}`.
4. **Import storyboard artwork**. Upload JPG/JPEG/PNG/WEBP or PDF. Use `multi` for many panels on a sheet or `single` for one panel per file. Original artwork is retained.
5. **Review detected panels**. Confirm order, correct bounding boxes, add a panel manually, delete false positives, rename, add notes, and reorder. Nested artwork is suppressed to avoid treating speech bubbles/inner frames as separate panels.
6. **Analyze**. Run project-wide analysis or re-analyze a panel. Review observations versus recommendation, confidence, uncertainty, provider, and review state. Accept, reject, or modify.
7. **Generate timeline**. KINEFRAME AI creates shots and a 24/25/30 fps timeline. Integer-frame durations and transitions are used by preview and render.
8. **Edit shots**. Adjust name, shot size, angle, duration, movement, transition, notes, and review status. Create/restore timeline versions. Use AI Director suggestions where available.
9. **Preview**. Play/pause, frame step, scrub, view original versus animated, inspect camera movement. Keep original artwork untouched.
10. **Render**. Choose MP4 or WebM, 720p/1080p/4k, quality, aspect ratio, FPS. Watch real job stage and progress. Cancel acknowledged jobs or retry failed/cancelled jobs.
11. **Export**. Download the rendered animatic. Create production deliverables where enabled. See render queue and export library.

## API overview

Versioned base: `/api/v1`.

### Auth

```text
POST   /auth/register
POST   /auth/login
POST   /auth/logout
POST   /auth/refresh
GET    /auth/me
PATCH  /auth/profile
POST   /auth/change-password
POST   /auth/forgot-password
POST   /auth/reset-password
GET    /auth/csrf
```

Access tokens are short-lived JWTs sent as `Authorization: Bearer <token>`. Refresh tokens are rotating, hashed at rest, HttpOnly, SameSite, revocable, and reuse-checked. CSRF double-submit `X-CSRF-Token` is required for refresh/logout. Tokens are not stored in `localStorage`.

### Projects

```text
GET    /projects
POST   /projects
GET    /projects/{project_id}
PATCH  /projects/{project_id}
DELETE /projects/{project_id}
POST   /projects/{project_id}/duplicate
GET    /dashboard/summary
```

### Storyboards and panels

```text
POST   /projects/{project_id}/storyboards/upload
GET    /projects/{project_id}/storyboards
GET    /projects/{project_id}/panels
POST   /storyboards/{storyboard_id}/detect-panels
GET    /storyboards/{storyboard_id}/panels
POST   /storyboards/{storyboard_id}/panels
PATCH  /panels/{panel_id}
DELETE /panels/{panel_id}
POST   /projects/{project_id}/panels/reorder
POST   /projects/{project_id}/panels/reading-order
```

### Analysis

```text
POST   /projects/{project_id}/analyze
POST   /panels/{panel_id}/analyze
GET    /panels/{panel_id}/analysis
GET    /panels/{panel_id}/analysis/history
POST   /projects/{project_id}/generate-timeline
POST   /shots/{shot_id}/suggest-camera
POST   /shots/{shot_id}/suggest-duration
GET    /ai/providers
GET    /ai/capabilities
GET    /ai/usage
```

### Timeline

```text
GET    /projects/{project_id}/timeline
PUT    /projects/{project_id}/timeline
GET    /projects/{project_id}/shots
PATCH  /shots/{shot_id}
POST   /projects/{project_id}/timeline/versions
GET    /projects/{project_id}/timeline/versions
POST   /timeline/versions/{version_id}/restore
POST   /projects/{project_id}/timeline/versions/{version_id}/restore
POST   /projects/{project_id}/assistant
POST   /projects/{project_id}/assistant/apply
POST   /projects/{project_id}/timeline/scene-markers
```

### Assets

```text
POST   /projects/{project_id}/assets/upload
GET    /projects/{project_id}/assets
GET    /assets/{asset_id}
GET    /assets/{asset_id}/download
DELETE /assets/{asset_id}
```

### Rendering and exports

```text
POST   /projects/{project_id}/render
GET    /jobs/{job_id}
GET    /render-jobs/{job_id}
POST   /render-jobs/{job_id}/cancel
POST   /render-jobs/{job_id}/retry
GET    /projects/{project_id}/jobs
GET    /projects/{project_id}/exports
GET    /exports
GET    /exports/{export_id}/download
DELETE /exports/{export_id}
```

### System

```text
GET /health/live
GET /health/ready
GET /api/v1/health/live
GET /api/v1/health/ready
GET /system/capabilities
GET /system/info
GET /notifications
PATCH /notifications/{notification_id}
```

### Errors

Consistent envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable message",
    "details": null,
    "request_id": "req_..."
  }
}
```

Async operations return HTTP `202` with a persistent job id. Resources are returned directly or as `{ "items", "total", "page", "page_size" }` where applicable.

### WebSockets

Connect to `/ws` or `/api/v1/ws`. Events include job progress and status updates. Polling `/jobs/{job_id}` remains a fallback.

## Data and storage model

MongoDB collections include:

```text
users
refresh_tokens
password_reset_tokens
projects
storyboard_pages
assets
panels
scenes
analyses
shots
timelines
timeline_versions
render_jobs
exports
notifications
audit_logs
ai_usage
```

Media keys are server-generated and ownership-scoped. Typical object-store layout:

```text
users/{owner_id}/projects/{project_id}/storyboard/...
users/{owner_id}/projects/{project_id}/panel/...
users/{owner_id}/projects/{project_id}/thumbnail/...
users/{owner_id}/projects/{project_id}/export/...
```

Mongo documents reference asset ids/storage keys; media bytes live in object storage. `server/storage` is only a non-Docker local fallback and generated runtime artifacts are ignored.

Timeline example shape:

```json
{
  "project_id": "...",
  "revision": 1,
  "fps": 24,
  "width": 1920,
  "height": 1080,
  "aspect_ratio": "16:9",
  "total_frames": 608,
  "tracks": [{ "id": "video", "type": "video", "clips": [] }],
  "scene_markers": []
}
```

Shot timing uses integer frames. Transition overlaps are counted in total duration. Camera keyframes are normalized to `[0, duration_frames]`, clamped, sorted, and endpoints completed.

## Rendering and exports

The renderer is timeline-authoritative. It builds per-shot camera animation, transitions, overlap-aware duration, safe framing, audio mixing where available, captions, and output settings. It uses argument arrays and never concatenates untrusted values into FFmpeg shell strings. It validates output with FFprobe before marking a job complete.

Render outputs:

- MP4 H.264 + AAC.
- WebM VP9 + Opus.

Production deliverables include:

- MP4 / WebM animatic.
- timeline JSON.
- shot list CSV.
- camera report.
- analysis report.
- contact sheet.
- PDF report.
- ZIP package.
- SRT.
- render report where supported.

Rendering runs in the `video_rendering` Celery queue in Docker. Job states include `queued`, `processing`, `cancel_requested`, `completed`, `failed`, `cancelled`. Cancel is acknowledged before `cancelled`.

## Testing, linting, and validation

### Backend

```bash
cd server
python -m ruff check app tests
python -m pytest -q
```

Tests include real MongoDB pipeline coverage in the local environment. The integration test uses unique test records in `kineframe_test` and a temporary local storage directory.

### Frontend

```bash
cd client
npm run lint
npm run test
npm run build
```

`npm run test` maps to `vitest run`. On npm 12.2.3, prefer `npm run test` over `npm run test -- --run`; npm itself can reject the appended `--run` flag. `npm run test -- --run` is equivalent on npm versions that forward args correctly. Build output goes to `client/dist`.

### Docker

```bash
docker compose config
docker compose build
docker compose up -d
docker compose exec nginx nginx -t
```

### Core commands required by repository policy

```bash
cd server && python -m ruff check app tests && python -m pytest -q
cd client && npm run lint && npm run test && npm run build
```

Rendering changes require FFprobe-validated smoke rendering. Docker was smoke-tested with a synthetic two-panel storyboard: detection, analysis, timeline, Celery render, MP4 download, health, and RustFS storage.

## Backups and restore

MongoDB backup script:

```bash
export MONGO_ROOT_USERNAME=admin
export MONGO_ROOT_PASSWORD=...
sh infrastructure/scripts/backup.sh kineframe-backup.archive.gz
```

Restore:

```bash
sh infrastructure/scripts/restore.sh kineframe-backup.archive.gz
```

Or use Makefile:

```bash
make backup
make restore
```

The backup script uses `mongodump` inside the Compose MongoDB service and gzip. The restore script uses `mongorestore --drop`. RustFS object data is in the `rustfs-data` volume; back it up consistently with MongoDB metadata. `docker compose down -v` deletes persistent data.

## Security notes

- Keep API keys, JWT secrets, database passwords, RustFS credentials, refresh tokens, and `.env` out of git.
- `.env` and `.env.*` are ignored; `.env.example` is the only exception.
- Production uses `APP_ENV=production`, `COOKIE_SECURE=true`, strong `JWT_SECRET`, private MongoDB/Redis/RustFS networks, TLS, restricted CORS, and no wildcard hosts.
- Access tokens are kept in memory in the frontend; no token in `localStorage`.
- Refresh tokens are HttpOnly, rotating, revoked on reuse, hashed at rest.
- CSRF double-submit is used for refresh/logout.
- Ownership checks protect every project, panel, shot, timeline, job, asset, export, and notification.
- Storage keys are server-generated; no arbitrary prefixes are trusted.
- File signature validation, size, dimension, and PDF page checks protect uploads.
- FFmpeg arguments are arrays; no shell concatenation.
- Untrusted storyboard text and AI output are treated as data, not instructions.
- Original artwork is never overwritten.
- Remote AI processing is optional and consent-gated.
- `GET /system/capabilities` reports provider, storage, task mode, Redis, FFmpeg/FFprobe, GPU, limits, and formats honestly.

## Project structure

```text
KINEFRAME-AI/
??? client/
?   ??? Dockerfile
?   ??? nginx.conf
?   ??? src/
?   ?   ??? components/       shared UI and editor components
?   ?   ??? components/ui/    shadcn-style Radix primitives
?   ?   ??? features/         feature modules
?   ?   ??? hooks/
?   ?   ??? layouts/
?   ?   ??? lib/              API, auth, camera, utilities
?   ?   ??? pages/
?   ?   ??? routes/
?   ?   ??? services/
?   ?   ??? stores/
?   ?   ??? styles/
?   ??? e2e/
?   ??? tests/
?   ??? package.json
??? server/
?   ??? Dockerfile
?   ??? app/
?   ?   ??? ai/               providers, vision, cinematography
?   ?   ??? api/v1/           versioned endpoints
?   ?   ??? core/             config, database, security, Redis
?   ?   ??? dependencies/
?   ?   ??? middleware/
?   ?   ??? models/
?   ?   ??? rendering/        FFmpeg renderer and shared camera math
?   ?   ??? repositories/
?   ?   ??? schemas/
?   ?   ??? services/
?   ?   ??? storage/          LocalStorage and S3Storage
?   ?   ??? websockets/
?   ?   ??? workers/          Celery app, pipelines, tasks
?   ??? scripts/
?   ??? tests/
?   ??? pyproject.toml
??? infrastructure/
?   ??? mongodb/              init scripts
?   ??? nginx/
?   ??? rustfs/
?   ??? monitoring/
?   ??? scripts/
??? docs/
??? .env.example
??? .gitignore
??? .dockerignore
??? docker-compose.yml
??? Makefile
??? AGENTS.md
??? IMPLEMENTATION_PLAN.md
??? PROGRESS.md
??? prompt.md
??? README.md
```

## Operational commands

```bash
# Docker
docker compose up --build -d
docker compose ps
docker compose logs -f
docker compose down
docker compose down -v
docker compose restart nginx

# Makefile
make up
make down
make logs
make ps
make build
make test
make backup
make restore

# Backend
cd server
python -m ruff check app tests
python -m pytest -q
python -m uvicorn app.main:app --reload --port 8000

# Frontend
cd client
npm ci
npm run dev
npm run lint
npm run test
npm run build
```

## Current status and known limitations

See `PROGRESS.md` for verified results. Current backend has a complete versioned API, real MongoDB storage, auth, projects, storyboard ingestion, OpenCV panel detection, structured AI analysis, timeline generation/versioning, render jobs, exports, WebSockets, local/S3 storage, Celery, and Docker/Nginx/RustFS deployment. Current frontend has auth, landing, dashboard, projects, storyboard import, panel review, analysis view, core editor, render queue, export library, settings, and dark/light theme.

Known remaining work includes full Konva Camera Director drag/resize, full multitrack timeline drag-and-drop/split/snap/undo/redo/keyboard shortcuts, audio waveforms, full i18n, broader Playwright E2E, monitoring profile, production TLS override, CI, and complete documentation. The editor is functional but not every prompt-stage feature is finished. `IMPLEMENTATION_PLAN.md` is target scope; `PROGRESS.md` is actual verified status.

## Troubleshooting

### Docker says required variable is not set

Create `.env` from `.env.example` and replace `JWT_SECRET`, `MONGO_ROOT_PASSWORD`, `MONGO_APP_PASSWORD`, `RUSTFS_ACCESS_KEY`, and `RUSTFS_SECRET_KEY`. Run Compose with `--env-file .env` or place `.env` in repository root.

### Port already in use

Change host port variables (`NGINX_HOST_PORT`, `CLIENT_HOST_PORT`, `API_HOST_PORT`, `MONGO_HOST_PORT`, `REDIS_HOST_PORT`, `RUSTFS_HOST_PORT`, `RUSTFS_CONSOLE_HOST_PORT`) in `.env`, update `APP_PUBLIC_URL`/`CORS_ORIGINS`, and ensure no local service conflicts. Internal service ports remain explicit in `docker-compose.yml`.

### `/health/ready` is not `status=ok`

Inspect `docker compose logs api`, `docker compose logs rustfs`, `docker compose logs mongodb`, and `docker compose logs redis`. `database`, `storage`, and `redis` checks are separate. If no Redis, non-Docker mode degrades to fallback; Docker should have Redis healthy. If RustFS is first starting, wait for health. Missing S3 keys are treated as `FileNotFoundError` for health probes.

### Nginx returns 502 after rebuilding API

Restart Nginx so it re-resolves dynamic Docker DNS:

```bash
docker compose restart nginx
```

The supplied Nginx config uses Docker DNS re-resolution; this is a useful recovery step after manual recreation.

### FFmpeg/FFprobe missing

In Docker, API and workers include FFmpeg. Locally install FFmpeg and verify `ffmpeg -version` and `ffprobe -version`. Do not silence render errors.

### Jobs stay queued

Ensure `TASK_MODE=celery`, Redis is healthy, and `worker-image`, `worker-ai`, `worker-render` are running. Check worker logs. Without Redis in non-Docker mode, `TASK_MODE=auto` runs in-process instead of Celery.

### `npm run test -- --run` fails on npm 12

Use `npm run test`. The package already invokes `vitest run`. This is an npm arg-forwarding/unknown-flag issue, not a test failure.
