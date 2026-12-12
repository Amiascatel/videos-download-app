import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlparse

import httpx

from app.services.url_validator import validate_public_url


class DirectUrlIntegration:
    @staticmethod
    def _media_details(url: str, headers: httpx.Headers) -> dict:
        mime_type = (headers.get("content-type") or "").split(";", 1)[0].lower()
        if not mime_type.startswith(("video/", "audio/")):
            return {
                "accepted": False,
                "reason": "The URL did not return a supported media MIME type.",
            }

        size_text = headers.get("content-length")
        size_bytes = int(size_text) if size_text and size_text.isdigit() else None
        content_range = headers.get("content-range")
        if content_range:
            match = re.fullmatch(r"bytes\s+\d+-\d+/(\d+)", content_range, re.IGNORECASE)
            if match:
                size_bytes = int(match.group(1))

        container = mime_type.split("/", 1)[1].split("+", 1)[0]
        if container == "x-matroska":
            container = "matroska"

        title = unquote(PurePosixPath(urlparse(url).path).name) or "Direct media"
        return {
            "accepted": True,
            "title": title,
            "mime_type": mime_type,
            "size_bytes": size_bytes,
            "formats": [
                {
                    "id": container,
                    "container": container,
                    "quality": None,
                    "size_bytes": size_bytes,
                    "estimated_size_bytes": size_bytes,
                    "size_source": "exact" if size_bytes is not None else None,
                    "has_video": mime_type.startswith("video/"),
                    "has_audio": mime_type.startswith("audio/"),
                    "mime_type": mime_type,
                }
            ],
        }

    @staticmethod
    def _redirect_url(current_url: str, response: httpx.Response) -> str | None:
        location = response.headers.get("location")
        if not location:
            return None
        return str(httpx.URL(current_url).join(location))

    async def inspect(self, url: str) -> dict:
        current_url = url
        for _ in range(5):
            validate_public_url(current_url)
            try:
                async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
                    response = await client.head(current_url)
                    if response.is_redirect:
                        redirect_url = self._redirect_url(current_url, response)
                        if not redirect_url:
                            break
                        current_url = redirect_url
                        continue

                    if response.status_code in {403, 405, 501}:
                        async with client.stream(
                            "GET",
                            current_url,
                            headers={"Range": "bytes=0-0"},
                        ) as range_response:
                            if range_response.is_redirect:
                                redirect_url = self._redirect_url(current_url, range_response)
                                if not redirect_url:
                                    break
                                current_url = redirect_url
                                continue
                            if not range_response.is_success:
                                return {
                                    "accepted": False,
                                    "failure_status": 502,
                                    "reason": f"The source returned HTTP status {range_response.status_code}.",
                                }
                            return self._media_details(current_url, range_response.headers)

                    if not response.is_success:
                        return {
                            "accepted": False,
                            "failure_status": 502,
                            "reason": f"The source returned HTTP status {response.status_code}.",
                        }

                    return self._media_details(current_url, response.headers)
            except httpx.TimeoutException:
                return {
                    "accepted": False,
                    "failure_status": 504,
                    "reason": "The media source took too long to respond.",
                }
            except httpx.HTTPError:
                return {
                    "accepted": False,
                    "failure_status": 502,
                    "reason": "The media source could not be reached.",
                }

        return {
            "accepted": False,
            "failure_status": 502,
            "reason": "The source exceeded the allowed redirect limit.",
        }
