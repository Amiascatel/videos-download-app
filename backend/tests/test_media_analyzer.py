import asyncio

from app.services.media_analyzer import analyze_media_url


def test_facebook_is_rejected_without_an_approved_integration():
    result = asyncio.run(
        analyze_media_url("https://www.facebook.com/watch/?v=123456")
    )

    assert result["accepted"] is False
    assert result["platform"] == "Facebook"
    assert "approved integration is not configured" in result["reason"]


def test_youtube_analysis_accepts_only_the_separate_user_cookie_session(monkeypatch):
    seen = {}

    async def inspect(_self, _url, cookie_export=None):
        seen["cookie_export"] = cookie_export
        return {
            "accepted": True,
            "formats": [],
            "download_available": False,
            "metadata_only": True,
        }

    monkeypatch.setattr("app.services.media_analyzer.YouTubeIntegration.inspect", inspect)
    result = asyncio.run(
        analyze_media_url("https://www.youtube.com/watch?v=public-sample")
    )

    assert result["accepted"] is True
    assert result["platform"] == "YouTube"
    # The MediaFlow JWT is not an extractor argument. Only the separately
    # decrypted YouTube session cookie can be provided here.
    assert seen["cookie_export"] is None


def test_repeated_analysis_uses_cached_result(monkeypatch):
    import json

    from app.services import media_analyzer

    class FakeCache:
        def __init__(self):
            self.values = {}

        async def get(self, key):
            return self.values.get(key)

        async def setex(self, key, _ttl, value):
            self.values[key] = value

    calls = 0

    async def inspect(_self, _url, cookie_export=None):
        nonlocal calls
        calls += 1
        return {"accepted": True, "formats": [], "download_available": False}

    monkeypatch.setattr(media_analyzer, "_analysis_cache", FakeCache())
    monkeypatch.setattr("app.services.media_analyzer.YouTubeIntegration.inspect", inspect)
    first = asyncio.run(media_analyzer.analyze_media_url("https://www.youtube.com/watch?v=cached"))
    second = asyncio.run(media_analyzer.analyze_media_url("https://www.youtube.com/watch?v=cached"))

    assert calls == 1
    assert first == second
    assert json.loads(next(iter(media_analyzer._analysis_cache.values.values()))) == first
