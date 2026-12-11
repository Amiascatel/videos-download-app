import asyncio

import httpx

from app.integrations.direct_url import DirectUrlIntegration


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
