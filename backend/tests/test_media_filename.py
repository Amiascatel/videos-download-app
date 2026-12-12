from app.services.media_filename import safe_download_filename, safe_storage_filename


def test_filename_uses_title_and_requested_output_extension():
    assert safe_download_filename("COS", "mp4") == "COS.mp4"
    assert safe_download_filename("COS", "mp3") == "COS.mp3"
    assert safe_download_filename("COS", "webm") == "COS.webm"
    assert safe_download_filename("COS", "wav") == "COS.wav"


def test_filename_preserves_spaces_and_multiple_artists():
    title = "Ndine Emma ft Way Dee, Chanda Na Kay & Frank Ro - HONDA FIT (Official Video)"
    assert safe_download_filename(title, "mp4") == f"{title}.mp4"


def test_filename_replaces_unsafe_characters_and_prevents_path_injection():
    assert safe_download_filename("../../CON: \"Song\"?*", "mp4") == "_.._CON_ _Song___.mp4"
    assert safe_download_filename("  ", "mp3") == "media.mp3"


def test_storage_names_are_unique_for_duplicate_titles():
    first = safe_storage_filename("Same title", "mp4", "job-1")
    second = safe_storage_filename("Same title", "mp4", "job-2")
    assert first == "Same title-job-1.mp4"
    assert second == "Same title-job-2.mp4"
    assert first != second


def test_existing_matching_extension_is_not_duplicated():
    assert safe_download_filename("COS.mp4", "mp4") == "COS.mp4"
