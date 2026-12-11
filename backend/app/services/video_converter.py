import os
import subprocess
from pathlib import Path
from typing import Literal

import imageio_ffmpeg


VIDEO_FORMATS = {"mp4", "webm", "mkv"}
AUDIO_FORMATS = {"mp3", "wav", "aac", "flac"}
QUALITY_PRESETS = {
    "low": {"video_bitrate": "800k", "audio_bitrate": "96k", "crf": "28"},
    "medium": {"video_bitrate": "2500k", "audio_bitrate": "192k", "crf": "23"},
    "high": {"video_bitrate": "5000k", "audio_bitrate": "320k", "crf": "18"},
}


class MediaProcessingError(RuntimeError):
    pass


class VideoConverter:
    def __init__(self, timeout_seconds: int = 21_600) -> None:
        self.ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        self.timeout_seconds = timeout_seconds

    def convert(
        self,
        source: str | Path,
        output: str | Path,
        output_format: Literal["mp4", "webm", "mkv", "mp3", "wav", "aac", "flac"],
        quality: Literal["low", "medium", "high"] = "medium",
    ) -> dict:
        source_path = Path(source).resolve()
        output_path = Path(output).resolve()

        if not source_path.is_file():
            raise MediaProcessingError("The source file was not found.")
        if output_format not in VIDEO_FORMATS | AUDIO_FORMATS:
            raise MediaProcessingError("The requested output format is not allowed.")
        if quality not in QUALITY_PRESETS:
            raise MediaProcessingError("The requested quality preset is not allowed.")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        preset = QUALITY_PRESETS[quality]

        if output_format in AUDIO_FORMATS:
            command = [
                self.ffmpeg,
                "-nostdin",
                "-y",
                "-i",
                str(source_path),
                "-vn",
                "-map",
                "0:a:0",
                "-b:a",
                preset["audio_bitrate"],
            ]
        else:
            command = [
                self.ffmpeg,
                "-nostdin",
                "-y",
                "-i",
                str(source_path),
                "-map",
                "0:v:0",
                "-map",
                "0:a?",
                "-c:v",
                "libvpx-vp9" if output_format == "webm" else "libx264",
                "-crf",
                preset["crf"],
                "-b:v",
                preset["video_bitrate"],
                "-c:a",
                "libopus" if output_format == "webm" else "aac",
                "-b:a",
                preset["audio_bitrate"],
            ]

        if output_format == "wav":
            command.extend(["-vn", "-acodec", "pcm_s16le"])
        elif output_format == "flac":
            command.extend(["-vn", "-acodec", "flac"])
        elif output_format == "aac":
            command.extend(["-vn", "-acodec", "aac"])
        elif output_format == "mp3":
            command.extend(["-vn", "-acodec", "libmp3lame"])

        command.append(str(output_path))

        try:
            subprocess.run(
                command,
                check=True,
                capture_output=True,
                timeout=self.timeout_seconds,
                stdin=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired as exc:
            output_path.unlink(missing_ok=True)
            raise MediaProcessingError("Media processing exceeded the allowed timeout.") from exc
        except subprocess.CalledProcessError as exc:
            output_path.unlink(missing_ok=True)
            error_text = exc.stderr.decode("utf-8", errors="replace").strip()
            raise MediaProcessingError(
                "Media processing failed. " + (error_text[-500:] if error_text else "")
            ) from exc

        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise MediaProcessingError("Media processing did not produce an output file.")

        return {
            "path": str(output_path),
            "format": output_format,
            "quality": quality,
            "size_bytes": output_path.stat().st_size,
        }
