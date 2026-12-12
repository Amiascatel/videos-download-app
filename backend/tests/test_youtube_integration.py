import asyncio

import httpx

from app.integrations.youtube import YouTubeIntegration, classify_youtube_error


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


def test_youtube_format_details_keep_distinct_fps_codecs_and_estimate_sizes():
    formats = YouTubeIntegration._public_formats({
        "duration": 120,
        "formats": [
            {"format_id": "avc30", "ext": "mp4", "height": 1080, "fps": 30, "vcodec": "avc1.640028", "acodec": "none", "tbr": 2400},
            {"format_id": "avc60", "ext": "mp4", "height": 1080, "fps": 60, "vcodec": "avc1.64002a", "acodec": "none", "tbr": 4200},
            {"format_id": "m4a", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "filesize_approx": 1_800_000},
            {"format_id": "drm", "ext": "mp4", "height": 2160, "vcodec": "avc1", "acodec": "none", "has_drm": True},
        ],
    })

    by_id = {item["id"]: item for item in formats}
    assert set(by_id) == {"avc30", "avc60", "m4a"}
    assert by_id["avc30"]["estimated_size_bytes"] == 36_000_000
    assert by_id["avc30"]["size_source"] == "bitrate"
    assert by_id["avc60"]["fps"] == 60
    assert by_id["avc60"]["video_codec"] == "avc1.64002a"
    assert by_id["m4a"]["size_source"] == "approximate"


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
    assert result["availability_code"] == "verification_required"
    assert "cannot bypass" in result["availability_message"]


def test_youtube_error_categories_are_clear_and_safe():
    cases = {
        "Sign in to confirm you're not a bot": "verification_required",
        "Sign in to confirm your age": "age_restricted",
        "Sign in to view this video": "sign_in_required",
        "This video is not available in your country": "geo_restricted",
        "The cookies are no longer valid": "session_invalid",
        "This video is private": "private_video",
        "HTTP Error 429: Too Many Requests": "rate_limited",
        "Unable to download API page: <urlopen error timed out>": "network_error",
        "HTTP Error 403: Forbidden": "request_denied",
        "Video unavailable": "video_unavailable",
        "No supported JavaScript runtime": "player_runtime_unavailable",
    }
    for message, expected_code in cases.items():
        code, user_message = classify_youtube_error(RuntimeError(message))
        assert code == expected_code
        assert user_message
        assert "http" not in user_message.lower()


def test_youtube_extractor_does_not_load_remote_challenge_code(monkeypatch):
    captured = {}

    class StubYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def extract_info(self, _url, download=False):
            return {"formats": []}

    monkeypatch.setattr("app.integrations.youtube.YoutubeDL", StubYoutubeDL)
    YouTubeIntegration._extract("https://www.youtube.com/watch?v=sample", False)
    assert captured["remote_components"] == []
    assert captured["js_runtimes"] == {"deno": {}}
    assert captured["cookiefile"] is None


def test_youtube_download_requests_the_selected_adaptive_pair_without_reencoding(monkeypatch):
    captured = {}

    class StubYoutubeDL:
        def __init__(self, options):
            captured.update(options)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def extract_info(self, _url, download=False):
            assert download is True
            return {"filepath": captured["outtmpl"]}

    monkeypatch.setattr("app.integrations.youtube.YoutubeDL", StubYoutubeDL)
    # The fake downloader does not need to create an actual file; patch the
    # final path existence check to exercise selector construction safely.
    monkeypatch.setattr("app.integrations.youtube.Path.is_file", lambda _self: True)
    monkeypatch.setattr("app.integrations.youtube.Path.stat", lambda _self: type("Stat", (), {"st_size": 1})())
    monkeypatch.setattr(
        YouTubeIntegration,
        "_extract",
        staticmethod(lambda _url, _download, _output, _size, _cookie, selector, merge, *_hooks: captured.update({"format": selector, "merge_output_format": merge}) or {"filepath": "sample.mp4"}),
    )
    result = YouTubeIntegration.download(
        "https://www.youtube.com/watch?v=sample",
        "sample.%(ext)s",
        1_000_000,
        video_format_id="137",
        audio_format_id="140",
        output_format="mp4",
    )

    assert result.name == "sample.mp4"
    assert captured["format"] == "137+140"
    assert captured["merge_output_format"] == "mp4"


def test_user_cookie_export_is_passed_only_via_temporary_file(monkeypatch):
    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t9999999999\tSID\ta-session-value\n"
    seen = {}

    def extract(_url, _download, _output=None, _size=None, cookiefile=None, *_args):
        if cookiefile is None:
            seen["anonymous_attempt"] = True
            raise RuntimeError("Sign in to view this video")
        path = Path(cookiefile)
        seen["path"] = path
        seen["contents"] = path.read_text(encoding="utf-8")
        return {"id": "user-owned", "title": "Authorized video", "formats": [
            {"format_id": "18", "ext": "mp4", "height": 360, "vcodec": "avc1", "acodec": "mp4a"},
        ]}

    from pathlib import Path
    monkeypatch.setattr(YouTubeIntegration, "_extract", staticmethod(extract))
    result = asyncio.run(YouTubeIntegration().inspect("https://www.youtube.com/watch?v=sample", cookie_text))
    assert result["accepted"]
    assert result["session_required"] is True
    assert seen["anonymous_attempt"] is True
    assert seen["contents"] == cookie_text
    assert not seen["path"].exists()


def test_public_formats_are_extracted_without_using_connected_session(monkeypatch):
    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t9999999999\tSID\ta-session-value\n"
    calls = []
    monkeypatch.setattr(
        YouTubeIntegration,
        "_extract",
        staticmethod(lambda _url, _download, *args: calls.append(args) or {
            "title": "Public",
            "formats": [{"format_id": "18", "ext": "mp4", "height": 360, "vcodec": "avc1", "acodec": "mp4a"}],
        }),
    )

    result = asyncio.run(YouTubeIntegration().inspect("https://www.youtube.com/watch?v=sample", cookie_text))

    assert result["download_available"] is True
    assert result["session_required"] is False
    assert calls == [()]


def test_geo_restriction_does_not_retry_with_user_session(monkeypatch):
    calls = []
    integration = YouTubeIntegration()
    monkeypatch.setattr(
        YouTubeIntegration,
        "_extract",
        staticmethod(lambda *_args: calls.append(True) or (_ for _ in ()).throw(RuntimeError("Not available in your country"))),
    )

    async def metadata_fallback(_url, message=None, code=None):
        return {"accepted": True, "title": "Video", "formats": [], "availability_code": code, "availability_message": message}

    monkeypatch.setattr(integration, "_oembed", metadata_fallback)
    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t9999999999\tSID\ta-session-value\n"
    result = asyncio.run(integration.inspect("https://www.youtube.com/watch?v=sample", cookie_text))

    assert len(calls) == 1
    assert result["availability_code"] == "geo_restricted"


def test_invalid_cookie_domains_are_rejected():
    import pytest
    from app.integrations.youtube_session import YouTubeSessionError, validate_cookie_export

    cookie_text = "# Netscape HTTP Cookie File\n.example.org\tTRUE\t/\tTRUE\t9999999999\tSID\tsecret\n"
    with pytest.raises(YouTubeSessionError):
        validate_cookie_export(cookie_text.encode())


def test_expired_youtube_cookie_export_is_rejected():
    import pytest
    from app.integrations.youtube_session import YouTubeSessionError, validate_cookie_export

    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1\tSID\texpired-value\n"
    with pytest.raises(YouTubeSessionError, match="unexpired"):
        validate_cookie_export(cookie_text.encode())


def test_cookie_session_encryption_uses_authenticated_ciphertext(monkeypatch):
    from types import SimpleNamespace
    from cryptography.fernet import Fernet
    from app.integrations import youtube_session

    key = Fernet.generate_key().decode()
    monkeypatch.setattr(youtube_session, "get_settings", lambda: SimpleNamespace(youtube_session_encryption_key=key))
    cookie_text = "# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t9999999999\tSID\tsecret\n"
    encrypted = youtube_session.encrypt_session(cookie_text)
    assert cookie_text not in encrypted
    assert youtube_session.decrypt_session(encrypted) == cookie_text
