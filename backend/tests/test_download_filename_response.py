from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.api.routes.downloads import deliver_download


def test_download_response_uses_persisted_media_filename():
    file_record = SimpleNamespace(
        object_key=__file__,
        download_filename="COS.mp3",
        deleted_at=None,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        mime_type="audio/mp3",
    )
    job = SimpleNamespace(status="completed", files=[file_record], requested_format="mp3")
    db = SimpleNamespace(get=lambda *_args: job)

    response = deliver_download("job-1", db)

    assert response.headers["content-disposition"] == 'attachment; filename="COS.mp3"'
