# Media Downloader Platform

## System architecture

```text
Browser / React
  |  HTTPS
  v
Nginx
  |- /api/* -> FastAPI
  |- /media/* -> short-lived signed download endpoint
  `- /       -> React static assets

FastAPI
  |- URL validation and platform detection
  |- Media analysis
  |- Job and download APIs
  |- Authentication and authorization
  |- SQLAlchemy repositories
  `- Celery task submission

Celery workers
  |- Media retrieval integrations
  |- FFprobe metadata inspection
  |- FFmpeg processing
  |- Storage service
  `- cleanup and expiration tasks

PostgreSQL  <- jobs, users, metadata, history
Redis       <- Celery broker/result backend/cache/rate limits
Local/S3    <- temporary and downloadable media
```

## Technology justification

- **React + JavaScript/TypeScript + Tailwind:** responsive component-driven UI with strong tooling and reusable design primitives.
- **FastAPI:** asynchronous Python APIs, Pydantic validation, dependency injection, OpenAPI generation, and strong typing.
- **SQLAlchemy + Alembic:** portable ORM and explicit, reviewable database migrations.
- **Celery + Redis:** bounded background processing, retries, scheduling, and horizontal worker scaling.
- **FFmpeg/FFprobe:** process-safe media conversion and metadata inspection.
- **PostgreSQL:** transactional job state, indexing, consistency, and relational reporting.
- **Docker Compose + Nginx:** reproducible environments and a reverse-proxy boundary.
- **S3-compatible storage:** production durability and decoupled file delivery; local storage is development-only.

## Project structure

```text
media-downloader/
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   ├── layouts/
│   │   ├── hooks/
│   │   ├── services/
│   │   └── App.tsx
│   ├── public/
│   ├── package.json
│   └── Dockerfile
├── backend/
│   ├── app/
│   │   ├── api/routes/
│   │   ├── core/
│   │   ├── integrations/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── workers/
│   │   ├── config.py
│   │   ├── database.py
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── nginx/
│   └── nginx.conf
├── docker-compose.yml
├── .env.example
├── ARCHITECTURE.md
└── README.md
```

## Core boundaries

- API routes validate HTTP input and invoke services; they do not run media commands.
- Platform integrations are isolated behind a common interface and only use permitted provider APIs or directly supplied authorized media.
- The media analyzer may inspect public metadata or user-authorized media. It must not bypass DRM, login walls, access controls, or provider protections.
- Workers own long-running retrieval, FFprobe, and FFmpeg operations.
- Storage owns local/S3 paths and expiring delivery tokens.
- Direct video URLs are allowed only after scheme, host, DNS, private-IP, port, redirect, MIME, and size checks.

## Database schema

### users

- `id`: UUID, primary key
- `email`: unique, normalized
- `password_hash`: nullable for future federated identity
- `display_name`
- `role`: `user` or `admin`
- `is_active`
- `created_at`, `updated_at`

### media_metadata

- `id`: UUID, primary key
- `source_url_hash`: SHA-256 identifier, never a raw secret-bearing URL
- `platform`
- `title`
- `duration_seconds`
- `thumbnail_url`
- `metadata_json`
- `created_at`

### processing_jobs

- `id`: UUID, primary key
- `user_id`: nullable or foreign key to `users`
- `media_metadata_id`: optional foreign key
- `job_type`: `download`, `convert`, or `extract`
- `status`: `pending`, `processing`, `completed`, `failed`, `expired`
- `progress`: integer, 0–100
- `requested_format`
- `requested_quality`
- `celery_task_id`
- `error_code`
- `error_message`: safe, user-facing text
- `actual_size_bytes`
- `started_at`, `completed_at`, `expires_at`, `created_at`

### processing_history

- `id`: UUID, primary key
- `job_id`
- `from_status`
- `to_status`
- `message`
- `created_at`

### file_records

- `id`: UUID, primary key
- `job_id`
- `object_key`
- `storage_backend`: `local` or `s3`
- `mime_type`
- `size_bytes`
- `sha256`
- `expires_at`
- `deleted_at`
- `created_at`

### conversion_jobs

- `id`: UUID, primary key
- `source_file_record_id`
- `output_format`
- `quality_preset`
- `audio_bitrate_kbps`
- `video_bitrate_kbps`
- `processing_job_id`

### user_preferences

- `user_id`: primary and foreign key
- `default_format`
- `default_quality`
- `preferences_json`

### abuse_reports

- `id`: UUID, primary key
- `reporter_user_id`
- `job_id`
- `reason`
- `details`
- `status`: `open`, `reviewed`, `resolved`
- `created_at`

## API specification

All endpoints are prefixed with `/api/v1`. JSON errors use:

```json
{
  "error": {
    "code": "invalid_url",
    "message": "The supplied URL is not supported."
  }
}
```

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create a user |
| `POST` | `/auth/login` | Start a session |
| `POST` | `/auth/logout` | End a session |
| `GET` | `/users/me` | Get current profile |
| `PATCH` | `/users/me` | Update profile/preferences |
| `POST` | `/urls/validate` | Validate and identify a URL |
| `POST` | `/media/analyze` | Analyze authorized media |
| `GET` | `/media/{id}/formats` | List available formats |
| `POST` | `/downloads/jobs` | Create a download/conversion job |
| `GET` | `/downloads/jobs` | List history |
| `GET` | `/downloads/jobs/{id}` | Get status and progress |
| `GET` | `/downloads/jobs/{id}/download` | Resolve a short-lived delivery URL |
| `POST` | `/conversions/jobs` | Convert or extract audio from an uploaded/authorized file |
| `POST` | `/uploads/chunked` | Start/continue a chunked upload |
| `DELETE` | `/uploads/{id}` | Cancel and clean an upload |
| `GET` | `/admin/users` | Administer users |
| `GET` | `/admin/jobs` | Monitor jobs |
| `GET` | `/admin/system` | Monitor resource/storage summary |
| `GET` | `/admin/reports` | Review abuse reports |

FastAPI will publish Swagger UI and ReDoc from the application.

## Security controls

- HTTPS only in deployed environments.
- Passwords hashed with Argon2.
- Short-lived access tokens and secure cookies.
- Role-based dependencies for admin endpoints.
- URL scheme allowlist, DNS resolution checks, private/link-local/reserved IP blocking, redirect validation, and port limits.
- No shell-based FFmpeg execution; pass argument arrays and a bounded subprocess timeout.
- MIME, magic-byte, extension, size, duration, resolution, and codec limits.
- Per-IP and per-user rate limits.
- Signed, expiring download links; no permanent user-supplied object URLs.
- Worker resource limits and queue concurrency limits.
- Job expiration and scheduled temporary-file cleanup.
- Structured logs with URL/query secrets and user credentials removed.
- Provider credentials loaded only from environment variables or a secret manager.

## Processing pipeline

1. Validate the URL or uploaded file.
2. Detect a provider integration.
3. Analyze available metadata and permitted formats.
4. Return no format that the provider did not explicitly expose.
5. Create a transactional job record.
6. Queue a Celery task.
7. Retrieve or copy the authorized source in the worker.
8. Probe and validate media.
9. Run FFmpeg only if conversion/transformation is required.
10. Store the output and create a file record.
11. Mark the job complete and schedule expiry.
12. Stream or redirect to a secure, expiring download.

## Phased implementation roadmap

1. **Architecture and project structure:** complete this stage.
2. **Frontend shell:** design system, homepage, shared layout, responsive pages.
3. **FastAPI and database:** configuration, SQLAlchemy, Alembic, Pydantic, health endpoints.
4. **URL safety:** validation, DNS checks, redirect limits, platform detection.
5. **Authorized integrations:** provider interface, direct URLs, and explicit provider adapters.
6. **Media processing:** FFprobe metadata, FFmpeg conversion, resource limits, storage.
7. **Background jobs:** Celery, Redis, retries, cancellation, cleanup, progress updates.
8. **Frontend integration:** analysis, job creation, status polling, history, downloads.
9. **Identity and dashboard:** authentication, profile, statistics, account settings.
10. **Admin, testing, deployment:** abuse controls, system metrics, Docker, Nginx, test suites.
