from pathlib import Path

from app.services.video_converter import VideoConverter


class MediaProcessor:
    def __init__(self, storage_dir: str, timeout_seconds: int = 21_600) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.converter = VideoConverter(timeout_seconds)

    def convert(
        self,
        source_path: str | Path,
        output_format: str,
        quality: str = "medium",
    ) -> dict:
        source = Path(source_path).resolve()
        output = self.storage_dir / f"{source.stem}.{output_format}"
        return self.converter.convert(source, output, output_format, quality)
