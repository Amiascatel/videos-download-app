import asyncio

import httpx

from app.integrations.direct_url import DirectUrlIntegration
from app.services.media_filename import safe_download_filename


def test_direct_media_falls_back_to_bounded_range_get(monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "HEAD":
            return httpx.Response(405, request=request)
        assert request.headers["range"] == "bytes=0-0"
        return httpx.Response(
            206,
            headers={
                "Content-Type": "video/mp4",
                "Content-Range": "bytes 0-0/1234",
            },
            content=b"x",
            request=request,
        )

    client_transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient

    def make_client(**kwargs):
        return real_async_client(transport=client_transport, **kwargs)

    monkeypatch.setattr("app.integrations.direct_url.validate_public_url", lambda _url: {})
    monkeypatch.setattr("app.integrations.direct_url.httpx.AsyncClient", make_client)

    result = asyncio.run(DirectUrlIntegration().inspect("https://media.example/video.mp4"))

    assert result["accepted"] is True
    assert result["formats"][0]["container"] == "mp4"
    assert result["formats"][0]["size_bytes"] == 1234


def test_direct_media_title_is_decoded_for_download_filename(monkeypatch):
    monkeypatch.setattr("app.integrations.direct_url.validate_public_url", lambda _url: {})
    real_async_client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(200, headers={"Content-Type": "video/mp4"}, request=request))
    monkeypatch.setattr("app.integrations.direct_url.httpx.AsyncClient", lambda **kwargs: real_async_client(transport=transport, **kwargs))

    result = asyncio.run(DirectUrlIntegration().inspect("https://media.example/Ndine%20Emma.mp4"))

    assert result["title"] == "Ndine Emma.mp4"
    assert safe_download_filename(result["title"], "mp4") == "Ndine Emma.mp4"
