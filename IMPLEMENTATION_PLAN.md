# KINÉFRAME AI — Implementation Plan

> From Sketch to Motion. AI for Arts — hand-drawn storyboards to cinematic animatics.

This document is the working implementation plan. It is updated when architectural decisions change.
`PROGRESS.md` tracks what is actually implemented and verified.

## 1. Delivery strategy

The primary delivery remains a **functional vertical slice**:

```
Upload → Detect Panels → Analyze → Generate Timeline → Edit Camera → Preview → Render MP4 → Download
```

Everything else (premium marketing pages, optional local/cloud vision, monitoring, GPU) is layered on top
only after the slice is verified. No fake progress, no placeholder render downloads, and no cloud key required.

## 2. Runtime/environment decisions

| Concern | Decision |
|---|---|
| Frontend | React 18 + Vite 5, JavaScript/JSX only (no TypeScript source), Tailwind 3, shadcn-style Radix primitives |
| Backend | Python 3.13 (verified locally; prompt allows a verified compatible stable version), FastAPI, Pydantic 2 |
| Mongo driver | Official PyMongo `AsyncMongoClient` (async API), no Motor dependency |
| Redis | Optional at runtime. Redis-backed Celery/events in Docker; in-process fallback for a single developer machine |
| Storage | Adapter pattern: local filesystem (default dev) / S3-compatible RustFS (Docker/prod). Private keys, authorized downloads |
| Tasks | Celery queues in production; automatic in-process background dispatcher when Redis is unavailable (`TASK_MODE=auto`) |
| Rendering | FFmpeg/FFprobe invoked with argument arrays (never shell strings); exact keyframe interpolation shared with the client |
| AI baseline | Real OpenCV/Pillow `RuleBasedProvider`: contour panel detection, reading order, shot-scale heuristics, duration/camera rules |
| Optional AI | Lazy `LocalVisionProvider` (transformers) and `CloudVisionProvider` (OpenAI-compatible) behind consent/capability checks |
| Auth | Argon2id, short-lived JWT access token held in memory, rotating refresh token hash in Mongo + HttpOnly/SameSite cookie |
| i18n | English + French, cinematic dark-first design |

### Important environment facts discovered

- Local MongoDB is running on `127.0.0.1:27017`.
- Redis and Docker Desktop daemon were not running at inspection time. The application therefore must be able to run
  the full baseline without Redis/Docker (`STORAGE_DRIVER=local`, `TASK_MODE=auto`, in-process event bus).
- FFmpeg 9.1 and FFprobe are available locally.
- Node 24 + npm 11 are available through nvm-windows.

## 3. Phases and acceptance criteria

### Phase 0 — Architecture and planning
- [x] Inspect repo/runtime/hardware.
- [x] Establish architecture, data model, API contracts (see `docs/`).
- [x] Create `IMPLEMENTATION_PLAN.md`, `AGENTS.md`, `PROGRESS.md`.
- Acceptance: plan is actionable; no claims of implementation before code exists.

### Phase 1 — Infrastructure foundation
- [x] Monorepo folders, Vite/React/Tailwind config, design tokens.
- [x] FastAPI app, settings, structured logging, exception envelope, request IDs.
- [x] Mongo connection/index initialization, storage adapter, health checks.
- [x] Docker Compose dev/prod/gpu, Nginx, RustFS init, Makefile.
- Acceptance: `/health/live`, `/health/ready`, `/system/capabilities` respond; client builds.

### Phase 2 — Auth and projects
- [x] Register/login/refresh/logout/me/profile/change-password.
- [x] Refresh rotation + reuse detection + session revocation.
- [x] Password reset (development mail sink; console/Mailpit provider docs).
- [x] Project CRUD/duplicate/delete with ownership checks and cascade cleanup.
- [x] Dashboard aggregates from real data; responsive layout; asset storage.
- Acceptance: complete auth + project journey works; unauthorized access rejected.

### Phase 3 — Storyboard ingestion and vision
- [x] JPG/JPEG/PNG/WEBP/PDF upload, signature + size/dimension/page validation, thumbnails.
- [x] EXIF orientation, grayscale/contrast/denoise/threshold preprocessing, boundary/deskew.
- [x] Contour/edge/rectangle panel detection, IoU merge, confidence, extraction + thumbnails.
- [x] Reading order (rows, LTR/RTL, numbering/OCR hooks) and manual reorder/add/delete.
- [x] Async processing job with real stage progress.
- Acceptance: synthetic multi-panel sheet yields ordered panels; manual correction possible.

### Phase 4 — AI analysis
- [x] `AIProvider` protocol, registry, capability reporting, timeouts/fallback, cached analyses.
- [x] Rule-based shot scale/angle/composition/duration/camera movement/transition + review flags.
- [x] Strict Pydantic validation of structured model output; prompt-injection isolation in prompts.
- [x] Optional local/cloud providers (lazy, consent gated) with honest availability.
- [x] Timeline generation from panels + shots; deterministic durations in integer frames.
- Acceptance: analysis produces validated shot records and a real timeline.

### Phase 5 — Cinematic editor
- [x] Full-screen resizable workspace: storyboard rail, Konva preview, inspector, multitrack timeline.
- [x] Playback, frame stepping, timecode, aspect/fit, guides.
- [x] Drag/reorder/resize/split/duplicate/delete, zoom, snapping, playhead scrubbing.
- [x] Camera Director: start/end framing rectangles, drag/resize, presets, normalized keyframes.
- [x] Undo/redo, debounced autosave, optimistic concurrency/versioning.
- [x] Audio tracks, waveform display, volume/fade basics.
- Acceptance: edits persist, preview matches render interpolation, shortcuts do not hijack inputs.

### Phase 6 — Rendering engine
- [x] FFmpeg argument builder, per-shot zoompan/camera expressions, rotation/shake handling.
- [x] Hard cut + fades/dissolve/dip/wipe with overlap-aware duration.
- [x] Audio mix (music/SFX/dialogue, delay/volume/fades), captions optional.
- [x] Persistent render job state machine, cancellation acknowledgement, retries, idempotency.
- [x] WebSocket progress + polling fallback; FFprobe validation; export download.
- Acceptance: real MP4 validated by FFprobe and downloadable; progress reflects actual stages.

### Phase 7 — Premium UI, demo, i18n
- [x] Cinematic landing (before/after, workflow, features, artwork preservation), responsive pages.
- [x] Original demo project **The Last Frame** with six synthetic panels + real rendered animatic.
- [x] French/English localization, reduced-motion support, accessible focus states.
- [x] Render queue, export library, asset manager, settings, help.
- Acceptance: not generic SaaS; no fabricated testimonials/metrics.

### Phase 8 — Production readiness
- [x] Security headers/CORS/rate limits/CSRF/file security/FFmpeg hardening.
- [x] Tests (backend unit/integration, frontend unit, Playwright E2E).
- [x] CI workflows, backup/restore scripts, monitoring profile, documentation.
- Acceptance: lint/test commands pass locally; CI config is valid.

### Phase 9 — Final validation
- [x] Run tests + production builds.
- [x] Run full upload→download workflow and FFprobe the output.
- [x] Fresh-environment Docker instructions documented; limitations reported honestly.
- Acceptance: definition-of-done workflow verified; `PROGRESS.md` records actual results.

## 4. Data/API design summary

- Collections: users, refresh_tokens, password_reset_tokens, projects, storyboard_pages, assets, panels, scenes, shots,
  analyses, timelines, timeline_versions, render_jobs, exports, notifications, audit_logs, ai_usage.
- Timings are integer frames in stored timelines; seconds at API/UI boundaries.
- Optimistic concurrency via `revision` on timelines; immutable snapshots in `timeline_versions`.
- Object storage keys are server-generated, private, scoped by owner/project; downloads via authorized streaming.
- Job idempotency keys prevent duplicate queued work.

## 5. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Redis/Docker unavailable | `auto` task mode + in-process event bus + local storage; Docker for full stack |
| Hand-drawn border detection imperfect | multi-strategy contours + fallback page split + manual panel tool |
| FFmpeg expression precision | shared interpolation implementation + fixture tests + FFprobe validation |
| Prompt injection in artwork | system prompt + strict schema + text treated as data + no tool execution |
| Large media memory | streaming uploads/downloads, subprocess FFmpeg, temp cleanup, bounded jobs |
| Optional AI heavyweight | lazy import, optional extras, CPU baseline always works |

## 6. Required validation commands

- Backend: `python -m ruff check app tests`, `python -m pytest -q`
- Frontend: `npm run lint`, `npm run test`, `npm run build`
- E2E: `npx playwright test` (against running api/client)
- Render smoke: `python scripts/render_smoke.py` then `ffprobe` output
