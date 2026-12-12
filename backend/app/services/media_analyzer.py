import asyncio
import hashlib
import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings
from app.integrations.direct_url import DirectUrlIntegration
from app.integrations.youtube import YouTubeIntegration
from app.services.platform_detector import detect_platform

logger = logging.getLogger(__name__)
settings = get_settings()
_analysis_slots = asyncio.Semaphore(4)
_analysis_cache = Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=0.2,
    socket_timeout=0.2,
)


def _cache_key(url: str, cookie_export: str | None) -> str:
    session_fingerprint = hashlib.sha256((cookie_export or "").encode("utf-8")).hexdigest()
    digest = hashlib.sha256(f"{url}\0{session_fingerprint}".encode("utf-8")).hexdigest()
    return f"media-analysis:v1:{digest}"


async def analyze_media_url(url: str, cookie_export: str | None = None) -> dict:
    cache_key = _cache_key(url, cookie_export)
    try:
        cached = await _analysis_cache.get(cache_key)
        if cached:
            return json.loads(cached)
    except (RedisError, json.JSONDecodeError):
        logger.debug("media analysis cache unavailable")

    async with _analysis_slots:
        platform = detect_platform(url)
        if platform.integration_key == "youtube":
            result = await YouTubeIntegration().inspect(url, cookie_export=cookie_export)
            result["platform"] = platform.name
        elif platform.integration_key != "direct_url":
            result = {
                "accepted": False,
                "reason": (
                    f"{platform.name} links cannot be analyzed because an approved integration "
                    "is not configured. This app will not bypass the provider's access restrictions."
                ),
                "platform": platform.name,
            }
        else:
            result = await DirectUrlIntegration().inspect(url)
            result["platform"] = platform.name
            result["download_available"] = result["accepted"]

    if result.get("accepted"):
        try:
            await _analysis_cache.setex(
                cache_key,
                max(1, settings.analysis_cache_ttl_seconds),
                json.dumps(result),
            )
        except RedisError:
            logger.debug("media analysis cache write failed")
    return result
