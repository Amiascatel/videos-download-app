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
