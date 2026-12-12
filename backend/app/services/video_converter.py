import os
import queue
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Literal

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
        duration_seconds: float | None = None,
        progress_callback: Callable[[dict], None] | None = None,
        preserve_quality: bool = False,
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

        common = [
            self.ffmpeg,
            "-nostdin",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source_path),
            "-progress",
            "pipe:1",
            "-nostats",
        ]
        if output_format in AUDIO_FORMATS:
            maps = ["-vn", "-map", "0:a:0"]
            copy_command = [*common, *maps, "-c:a", "copy", str(output_path)]
            encode_command = [
                *common,
                *maps,
                "-b:a",
                "320k" if preserve_quality else preset["audio_bitrate"],
            ]
        else:
            maps = ["-map", "0:v:0", "-map", "0:a?"]
            copy_command = [*common, *maps, "-c", "copy"]
            if output_format == "mp4":
                copy_command.extend(["-movflags", "+faststart"])
            copy_command.append(str(output_path))
            encode_command = [
                *common,
                *maps,
                "-c:v",
                "libvpx-vp9" if output_format == "webm" else "libx264",
                "-crf",
                "18" if preserve_quality else preset["crf"],
                "-c:a",
                "libopus" if output_format == "webm" else "aac",
                "-b:a",
                "320k" if preserve_quality else preset["audio_bitrate"],
            ]
            if not preserve_quality:
                encode_command.extend(["-b:v", preset["video_bitrate"]])
            elif output_format != "webm":
                encode_command.extend(["-preset", "veryfast"])

        if output_format == "wav":
            encode_command.extend(["-vn", "-acodec", "pcm_s16le"])
        elif output_format == "flac":
            encode_command.extend(["-vn", "-acodec", "flac"])
        elif output_format == "aac":
            encode_command.extend(["-vn", "-acodec", "aac"])
        elif output_format == "mp3":
            encode_command.extend(["-vn", "-acodec", "libmp3lame"])
        encode_command.append(str(output_path))

        try:
            self._run(copy_command, output_path, duration_seconds, progress_callback)
        except subprocess.CalledProcessError:
            output_path.unlink(missing_ok=True)
            self._run(encode_command, output_path, duration_seconds, progress_callback)

        if not output_path.is_file() or output_path.stat().st_size == 0:
            raise MediaProcessingError("Media processing did not produce an output file.")

        if progress_callback:
            progress_callback({"out_time_seconds": duration_seconds, "speed": None, "complete": True})
        return {
            "path": str(output_path),
            "format": output_format,
            "quality": quality,
            "size_bytes": output_path.stat().st_size,
        }

    def _run(
        self,
        command: list[str],
        output_path: Path,
        duration_seconds: float | None,
        progress_callback: Callable[[dict], None] | None,
    ) -> None:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            text=True,
            bufsize=1,
        )
        progress_values: dict[str, str] = {}
        assert process.stdout is not None
        progress_lines: queue.Queue[str | None] = queue.Queue()

        def read_progress_lines() -> None:
            for progress_line in process.stdout:
                progress_lines.put(progress_line)
            progress_lines.put(None)

        reader = threading.Thread(target=read_progress_lines, daemon=True)
        reader.start()
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                process.kill()
                process.wait()
                output_path.unlink(missing_ok=True)
                raise MediaProcessingError("Media processing exceeded the allowed timeout.")
            try:
                line = progress_lines.get(timeout=min(0.5, remaining))
            except queue.Empty:
                continue
            if line is None:
                break
            key, separator, value = line.rstrip().partition("=")
            if not separator:
                continue
            progress_values[key] = value
            if key == "progress" and progress_callback:
                try:
                    seconds = int(progress_values.get("out_time_ms", "0")) / 1_000_000
                except ValueError:
                    seconds = 0
                progress_callback({
                    "out_time_seconds": seconds,
                    "duration_seconds": duration_seconds,
                    "speed": progress_values.get("speed"),
                    "complete": value == "end",
                })
        stderr = process.stderr.read() if process.stderr else ""
        return_code = process.wait()
        if return_code:
            output_path.unlink(missing_ok=True)
            raise subprocess.CalledProcessError(return_code, command, stderr=stderr.encode("utf-8", errors="replace"))
