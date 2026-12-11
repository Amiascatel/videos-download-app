# MediaFlow

An authorized media analysis, conversion, and download platform built with React, FastAPI, PostgreSQL, Redis, Celery, and FFmpeg.

## Stage status

- Stage 1: architecture and database/API design complete
- Stage 2: React/Tailwind responsive homepage complete
- Stage 3: FastAPI, SQLAlchemy, and Alembic foundation complete

## Frontend

```powershell
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`

### Upload and convert a file

Use the **Convert an audio or video file** form on the homepage. Supported input
containers are MP4/M4V/MOV, WebM/MKV, MP3/M4A/AAC, WAV, FLAC, and OGG. Choose an
output format and quality; the API streams the upload to temporary storage and
a Celery worker runs FFmpeg. Completed output is available for 24 hours.

### Optional browser companion

The Chrome extension in `browser-extension/` scans a page only after you click
**Scan this page**. It finds direct URLs in visible media elements and ordinary
file links; it does not inspect network traffic, cookies, DRM, or protected
streams.

1. Start the app with `docker compose up --build -d`.
2. Open `chrome://extensions` and enable **Developer mode**.
3. Choose **Load unpacked** and select the `browser-extension` folder.
4. On a page with a direct media file link, open the extension and click **Scan this page**.
5. Choose **Open in MediaFlow**, then click **Analyze media** in the app.

## Backend

Create and activate a virtual environment, then install dependencies:

```powershell
cd backend
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

API: `http://localhost:8000`

Swagger: `http://localhost:8000/docs`

## PostgreSQL and Docker

Copy `.env.example` to `.env`, adjust secrets, then run:

```powershell
docker compose up --build -d
docker compose logs -f backend
```

The backend runs `alembic upgrade head` before starting FastAPI. Wait for the
backend logs to show that Uvicorn has started before registering or analyzing
media. Existing database volumes are preserved; no volume deletion is required.

URL analysis supports public direct audio/video file URLs and YouTube metadata
through its official oEmbed endpoint. YouTube previews are metadata-only and do
not expose downloadable formats. Other platform URLs without an implemented
official provider API return an explanatory error. The application does not
bypass login, DRM, or provider download restrictions.
