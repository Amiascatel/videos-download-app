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

URL analysis supports public direct audio/video file URLs and YouTube formats
available to yt-dlp without bypassing access controls. yt-dlp is pinned to a
current release range and FFmpeg is installed in the backend image. Other
platform URLs without an implemented approved integration return an explanatory
error.

### Optional YouTube account session

YouTube's Data API OAuth scopes do not provide a media-stream download API.
MediaFlow therefore does not offer a misleading Google OAuth connection. An
account holder can instead upload their own Netscape-format YouTube browser
cookie export. yt-dlp supports cookie files; the app validates the cookie
domains, encrypts the export in the database, and writes it to a private,
temporary file only while analyzing or processing that user's request. It never
reads cookies from the server's browser, and it does not defeat sign-in checks,
age restrictions, DRM, or anti-bot controls. If YouTube still denies access,
MediaFlow reports the reason and suggests uploading an original file the user
owns.

Before using this feature, configure a unique Fernet key in the **local,
untracked** `.env` file. Generate one with:

```powershell
py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set the result as `YOUTUBE_SESSION_ENCRYPTION_KEY`. Keep it backed up in a
secrets manager: changing or losing it makes saved sessions unreadable. Users
connect or remove their own session under **Account**. Never send cookie exports
to anyone else or commit them to source control.

To export your own browser session, follow yt-dlp's documented
[cookie export instructions](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp)
on your own computer, then upload the resulting Netscape `.txt` file. Do not
upload cookies from someone else's account.

### Backend tests

```powershell
docker compose run --rm --no-deps -e PYTHONPATH=/app -v "${PWD}/backend/tests:/tmp/mediaflow-tests:ro" backend pytest -q -p no:cacheprovider /tmp/mediaflow-tests
```

You can also verify installed tools with
`docker compose exec backend python -c "import yt_dlp; print(yt_dlp.version.__version__)"`
and `docker compose exec backend ffmpeg -version`. The tests mock YouTube
responses; a real YouTube extraction test requires an authorized URL and an
account session when YouTube requests one.
