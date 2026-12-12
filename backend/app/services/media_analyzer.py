from app.integrations.direct_url import DirectUrlIntegration
from app.integrations.youtube import YouTubeIntegration
from app.services.platform_detector import detect_platform


async def analyze_media_url(url: str, cookie_export: str | None = None) -> dict:
    platform = detect_platform(url)
    if platform.integration_key == "youtube":
        result = await YouTubeIntegration().inspect(url, cookie_export=cookie_export)
        result["platform"] = platform.name
        return result

    if platform.integration_key != "direct_url":
        return {
            "accepted": False,
            "reason": (
                f"{platform.name} links cannot be analyzed because an approved integration "
                "is not configured. This app will not bypass the provider's access restrictions."
            ),
            "platform": platform.name,
        }

    result = await DirectUrlIntegration().inspect(url)
    result["platform"] = platform.name
    result["download_available"] = result["accepted"]
    return result
