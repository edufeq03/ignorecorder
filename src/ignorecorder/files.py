"""File naming, path resolution, collision handling, and MP3 integrity checks."""

from __future__ import annotations

import datetime
import shutil
import subprocess
from pathlib import Path

from ignorecorder.config import DEFAULT_FILENAME_PREFIX
from ignorecorder.errors import RecordingError, ValidationError


def generate_default_filename(now: datetime.datetime | None = None) -> str:
    """Generate a timestamped default MP3 filename."""
    current = now or datetime.datetime.now()
    timestamp = current.strftime("%Y%m%d_%H%M%S")
    return f"{DEFAULT_FILENAME_PREFIX}{timestamp}.mp3"


def sanitize_filename(raw_name: str) -> str:
    """Validate and normalize a user-supplied MP3 filename (without directory components)."""
    if not isinstance(raw_name, str):
        raise ValidationError("Filename must be text.")

    stripped = raw_name.strip()
    if not stripped:
        return generate_default_filename()

    if "\x00" in stripped or "\n" in stripped or "\r" in stripped:
        raise ValidationError("Filename contains invalid control characters.")

    # Reject path traversal or directory separators in the filename field
    if "/" in stripped or "\\" in stripped:
        raise ValidationError("Filename must not contain directory separators ('/' or '\\').")

    if stripped in {".", ".."}:
        raise ValidationError("Filename cannot be '.' or '..'.")

    if stripped.startswith("-"):
        stripped = f"_{stripped}"

    if not stripped.lower().endswith(".mp3"):
        stripped = f"{stripped}.mp3"

    if stripped.lower() == ".mp3":
        raise ValidationError("Please provide a valid filename before '.mp3'.")

    return stripped


def resolve_output_directory(raw_dir: str | Path | None, *, create: bool = True) -> Path:
    """Resolve and optionally create the destination directory."""
    if raw_dir is None or (isinstance(raw_dir, str) and not raw_dir.strip()):
        directory = Path.cwd()
    else:
        directory = Path(raw_dir).expanduser()

    if directory.exists() and not directory.is_dir():
        raise ValidationError(f"Destination path is not a directory: {directory}")

    if create:
        try:
            directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ValidationError(f"Cannot create destination directory '{directory}': {exc}") from exc

    return directory.resolve()


def resolve_output_path(
    directory: str | Path | None,
    filename: str | None = None,
    *,
    create_dir: bool = True,
    avoid_auto_collision: bool = True,
) -> Path:
    """Combine directory and filename into a validated absolute MP3 output path."""
    resolved_dir = resolve_output_directory(directory, create=create_dir)
    clean_name = sanitize_filename(filename or "")
    output_path = resolved_dir / clean_name

    if avoid_auto_collision and output_path.exists() and clean_name.startswith(DEFAULT_FILENAME_PREFIX):
        stem = Path(clean_name).stem
        for index in range(1, 1000):
            candidate = resolved_dir / f"{stem}_{index}.mp3"
            if not candidate.exists():
                output_path = candidate
                break

    return output_path


def resolve_cli_output_path(raw_output: str | None, *, create_dir: bool = True) -> Path:
    """Resolve a full file path provided via the CLI `-o/--output` option."""
    if raw_output is None or not raw_output.strip():
        return resolve_output_path(Path.cwd(), None, create_dir=create_dir)

    raw_path = Path(raw_output.strip()).expanduser()
    if raw_path.exists() and raw_path.is_dir():
        return resolve_output_path(raw_path, None, create_dir=create_dir)

    parent = raw_path.parent if str(raw_path.parent) else Path.cwd()
    return resolve_output_path(
        parent,
        raw_path.name,
        create_dir=create_dir,
        avoid_auto_collision=False,
    )


def has_valid_mp3_header(data: bytes) -> bool:
    """Check whether raw bytes start with an ID3v2 tag or a valid MPEG audio frame sync."""
    if len(data) < 4:
        return False

    # ID3v2 tag header ("ID3")
    if data[:3] == b"ID3":
        return True

    # MPEG audio frame sync: 11 set bits (0xFF followed by 0xE0 mask), valid version & layer
    if data[0] == 0xFF and (data[1] & 0xE0) == 0xE0:
        version_bits = (data[1] >> 3) & 0x03
        layer_bits = (data[1] >> 1) & 0x03
        # version != 01 (reserved), layer == 01 (Layer III / MP3)
        return version_bits != 0x01 and layer_bits == 0x01

    return False


def probe_mp3_with_ffprobe(path: Path, timeout: float = 5.0) -> bool:
    """Verify MP3 stream codec and duration using ffprobe when available in PATH.

    Returns True when ffprobe confirms a valid MP3 audio stream with positive duration,
    or when ffprobe is not installed (allowing header-based fallback).
    """
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return True

    try:
        res = subprocess.run(
            [
                ffprobe,
                "-v", "error",
                "-select_streams", "a:0",
                "-show_entries", "stream=codec_name:format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False

    if res.returncode != 0:
        return False

    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    if len(lines) < 2 or lines[0] != "mp3":
        return False

    try:
        duration = float(lines[1])
    except ValueError:
        return False

    return duration > 0.0


def verify_mp3_file(path: Path, *, check_stream: bool = True) -> int:
    """Verify that the recorded MP3 file exists, is non-empty, and has valid MP3 integrity."""
    if not path.exists():
        raise RecordingError(f"Output file was not created: {path}")

    size = path.stat().st_size
    if size <= 0:
        raise RecordingError("Recorded MP3 file is empty (0 bytes).")

    try:
        with path.open("rb") as handle:
            header = handle.read(16)
    except OSError as exc:
        raise RecordingError(f"Could not read recorded file '{path}': {exc}") from exc

    if not has_valid_mp3_header(header):
        raise RecordingError("Output file does not appear to be a valid MP3 stream.")

    if check_stream and not probe_mp3_with_ffprobe(path):
        raise RecordingError(
            "Recorded MP3 file failed stream integrity verification (invalid or truncated audio)."
        )

    return size


def format_file_size(size_bytes: int) -> str:
    """Format a byte count as a human-readable KB or MB string."""
    kb = size_bytes / 1024
    if kb < 1024:
        return f"{kb:.1f} KB"
    mb = kb / 1024
    return f"{mb:.2f} MB"
