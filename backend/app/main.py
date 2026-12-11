from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.api.routes.urls import router as urls_router
from app.api.routes.media import router as media_router
from app.api.routes.downloads import router as downloads_router
from app.api.routes.users import router as users_auth_router, users_router
from app.api.routes.admin import router as admin_router
from app.api.routes.uploads import router as uploads_router
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(urls_router, prefix=settings.api_prefix)
app.include_router(media_router, prefix=settings.api_prefix)
app.include_router(downloads_router, prefix=settings.api_prefix)
app.include_router(users_auth_router, prefix=settings.api_prefix)
app.include_router(users_router, prefix=settings.api_prefix)
app.include_router(admin_router, prefix=settings.api_prefix)
app.include_router(uploads_router, prefix=settings.api_prefix)


@app.get("/health")
def health():
    return {"status": "ok", "environment": settings.environment}


@app.get(f"{settings.api_prefix}/health")
def api_health():
    return {"status": "ok", "environment": settings.environment}
