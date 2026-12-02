# AGENTS.md — KINÉFRAME AI

Repository-level instructions for coding agents. Read this before changing code.
`prompt.md` is the product specification; this file explains how to work within the repository.

## Mission

KINÉFRAME AI transforms hand-drawn storyboard artwork into real, editable cinematic animatics.
It must remain a functional application — never a static mockup, never fake AI, never fake render progress.

## Architecture (authoritative)

- `client/` — React + Vite, **JSX/JavaScript only**. Tailwind + shadcn-style Radix components.
- `server/` — FastAPI modular monolith. Versioned API at `/api/v1`.
- `server/app/ai/` — provider adapters + OpenCV/vision/cinematography pipeline.
- `server/app/rendering/` — deterministic FFmpeg animatic renderer.
- `server/app/workers/` — Celery workers; in-process fallback when Redis is absent (`TASK_MODE=auto`).
- `infrastructure/` — Nginx, Mongo init, RustFS, monitoring, scripts.
- `docs/` — architecture, design, API, AI, rendering, security, deployment, evaluation, ADRs.

Key rules:

1. MongoDB is authoritative for users/projects/panels/shots/timelines/jobs/exports.
2. Redis is transient (cache, queue, events, rate limit). Never permanent truth.
3. Media lives in object storage (local adapter or RustFS/S3), never in Mongo documents.
4. The timeline is the single authoritative representation used by preview and export.
5. Timeline timing is integer frames. Convert at API/UI boundaries.
6. Expensive work runs in workers, never inside HTTP handlers.
7. Ownership checks are explicit for every resource. Never trust `owner_id` from a request.
8. Storage keys are server-generated. Downloads must be authenticated or short-lived signed URLs.

## Allowed technologies

Frontend: React/Vite, Tailwind, Radix/shadcn-style UI, React Router, TanStack Query, Zustand, Axios,
React Hook Form, Zod, Lucide, Motion (`motion/react`), React Konva/Konva, dnd-kit, Wavesurfer.js,
Sonner, i18next, Vitest/RTL, Playwright.

Backend: Python 3.12/3.13, FastAPI, Uvicorn, Pydantic v2 + Settings, PyMongo async, MongoDB, Redis,
Celery, WebSockets, Pillow, OpenCV, NumPy, optional PyTorch/Transformers, FFmpeg/FFprobe, PyJWT,
Argon2, Pytest, Ruff.

Do NOT add TypeScript source, Next.js, Kubernetes, paid-API requirements, or unverified packages.

## Conventions

- Python: async endpoints for I/O; repository/service/adaptor separation; typed Pydantic schemas;
  `ruff` clean; structured logs; UTC datetimes; narrow exceptions mapped to consistent error envelope.
- JS: functional components, hooks, small focused modules, `@/` alias; no comments unless needed;
  accessible labels/focus states; no emoji UI icons; use Lucide icons.
- API errors: `{ "error": { "code", "message", "details", "request_id" } }`.
- API success envelopes are direct resources or `{ items, total, page, page_size }`.
- Never concatenate untrusted values into FFmpeg shell strings. Use argument arrays.

## Security checklist for any change

- Validate file signatures (not just extensions), sizes, dimensions, PDF page counts.
- Escape/sanitize annotations; treat storyboard text and AI output as untrusted data.
- Keep API keys server-side; require explicit consent for remote artwork processing.
- Refresh tokens: hash at rest, rotate, revoke on reuse. No tokens in localStorage.
- CORS/CSRF/security headers/rate limits remain intact.
- No secrets in git. Update `.env.example` for new variables, never real credentials.

## Testing requirements

Every core change must keep these green:

```bash
cd server && python -m ruff check app tests && python -m pytest -q
cd client && npm run lint && npm run test -- --run && npm run build
```

Rendering changes require an FFprobe-validated smoke render. AI changes require structured-output validation tests.
Do not suppress errors or fabricate results. Mark unimplemented optional features honestly in `PROGRESS.md`.

## Resuming implementation

1. Read `PROGRESS.md` — it contains exact completed/remaining tasks, decisions, test results, blockers.
2. Read `IMPLEMENTATION_PLAN.md` for phase acceptance criteria.
3. Inspect recent files and run the validation commands before editing.
4. Update `PROGRESS.md` after each phase with real commands/results.

## Destructive-change safeguards

- Do not delete unrelated files, drop databases, or mass-rewrite files without checking ownership.
- Project deletion is explicit and cascades only project-scoped storage keys, never arbitrary prefixes.
- Render/detection retries must be idempotent and bounded.
- Cancel must be acknowledged by the worker before state becomes `cancelled`.
