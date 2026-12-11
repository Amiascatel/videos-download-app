from urllib.parse import urlparse

from app.integrations.base import PlatformInfo


PLATFORM_HOSTS = {
    "youtube.com": "YouTube",
    "youtu.be": "YouTube",
    "facebook.com": "Facebook",
    "fb.watch": "Facebook",
    "tiktok.com": "TikTok",
    "instagram.com": "Instagram",
    "x.com": "X",
    "twitter.com": "X",
    "vimeo.com": "Vimeo",
    "redd.it": "Reddit",
    "reddit.com": "Reddit",
}


def detect_platform(url: str) -> PlatformInfo:
    hostname = (urlparse(url).hostname or "").lower().rstrip(".")
    if hostname.startswith("www."):
        hostname = hostname[4:]

    for domain, name in PLATFORM_HOSTS.items():
        if hostname == domain or hostname.endswith(f".{domain}"):
            return PlatformInfo(name=name, integration_key=name.lower().replace(" ", "_"), is_direct_url=False)

    return PlatformInfo(name="Direct URL", integration_key="direct_url", is_direct_url=True)
