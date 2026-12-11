import asyncio

import httpx

from app.integrations.youtube import YouTubeIntegration


def test_youtube_oembed_returns_metadata_without_download_formats(monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.youtube.com"
        assert request.url.path == "/oembed"
        assert request.url.params["format"] == "json"
        return httpx.Response(
            200,
            json={
                "title": "Authorized creator video",
                "thumbnail_url": "https://i.ytimg.com/vi/example/hqdefault.jpg",
            },
            request=request,
        )

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "app.integrations.youtube.httpx.AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )
    monkeypatch.setattr(YouTubeIntegration, "_extract", lambda *_args: (_ for _ in ()).throw(RuntimeError("unavailable")))

    result = asyncio.run(
        YouTubeIntegration().inspect("https://www.youtube.com/watch?v=example")
    )

    assert result["accepted"] is True
    assert result["id"] == "example"
    assert result["title"] == "Authorized creator video"
    assert result["formats"] == []
    assert result["download_available"] is False


def test_youtube_reports_only_real_supported_non_drm_formats(monkeypatch):
    info = {
        "id": "public-sample",
        "title": "Public sample",
        "thumbnail": "https://i.ytimg.com/sample.jpg",
        "formats": [
            {"format_id": "18", "ext": "mp4", "height": 360, "vcodec": "avc1", "acodec": "mp4a", "filesize": 1000},
            {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "aac", "filesize": 500},
            {"format_id": "251", "ext": "webm", "height": 720, "vcodec": "vp9", "acodec": "none", "has_drm": True},
            {"format_id": "999", "ext": "unknown", "height": 1080, "vcodec": "h264", "acodec": "none"},
        ],
    }
    monkeypatch.setattr(YouTubeIntegration, "_extract", lambda *_args: info)

    result = asyncio.run(YouTubeIntegration().inspect("https://www.youtube.com/watch?v=public-sample"))

    assert result["download_available"] is True
    assert result["metadata_only"] is False
    assert [item["id"] for item in result["formats"]] == ["18", "140"]


def test_youtube_extraction_falls_back_to_metadata(monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"title": "Preview", "thumbnail_url": "https://img.example/thumb.jpg"}, request=request)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        YouTubeIntegration,
        "_extract",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("Sign in to confirm you're not a bot")),
    )
    monkeypatch.setattr(
        "app.integrations.youtube.httpx.AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    result = asyncio.run(YouTubeIntegration().inspect("https://www.youtube.com/watch?v=sample"))

    assert result["accepted"] is True
    assert result["metadata_only"] is True
    assert result["formats"] == []
    assert "requires sign-in verification" in result["availability_message"]
