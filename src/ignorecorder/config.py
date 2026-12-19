"""Application constants, input validation, and lightweight user settings."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from ignorecorder.errors import ValidationError

APP_NAME = "IgnoRecorder"
APP_TITLE = "IgnoRecorder — System Audio Recorder (MP3)"
APP_SLUG = "ignorecorder"

SUPPORTED_BITRATES = ("128k", "192k", "256k", "320k")
DEFAULT_BITRATE = "192k"
DEFAULT_FILENAME_PREFIX = "system_audio_"

_BITRATE_PATTERN = re.compile(r"^(\d{2,3})k$", re.IGNORECASE)
MIN_BITRATE_KBPS = 32
MAX_BITRATE_KBPS = 320


@dataclass
class RecorderSettings:
    """Persistent user preferences for the desktop interface."""

    output_dir: str
    bitrate: str = DEFAULT_BITRATE


def validate_bitrate(bitrate: str) -> str:
    """Validate and normalize an MP3 bitrate string (e.g. '192k')."""
    if not isinstance(bitrate, str):
        raise ValidationError("Bitrate must be a string such as '192k'.")

    cleaned = bitrate.strip().lower()
    match = _BITRATE_PATTERN.match(cleaned)
    if not match:
        raise ValidationError(
            f"Invalid bitrate '{bitrate}'. Use a value like 128k, 192k, 256k, or 320k."
        )

    kbps = int(match.group(1))
    if not (MIN_BITRATE_KBPS <= kbps <= MAX_BITRATE_KBPS):
        raise ValidationError(
            f"Bitrate must be between {MIN_BITRATE_KBPS}k and {MAX_BITRATE_KBPS}k."
        )

    return f"{kbps}k"


def validate_duration(duration: int | None) -> int | None:
    """Validate an optional recording duration in seconds."""
    if duration is None:
        return None
    if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
        raise ValidationError("Duration must be a positive integer (in seconds).")
    return duration


def get_config_path() -> Path:
    """Return the XDG-compliant configuration file path."""
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base_dir = Path(xdg_config).expanduser() if xdg_config else Path.home() / ".config"
    return base_dir / APP_SLUG / "config.json"


def load_settings(default_dir: Path | None = None, config_path: Path | None = None) -> RecorderSettings:
    """Load saved user settings, falling back safely to defaults on any error."""
    fallback_dir = str((default_dir or Path.cwd()).resolve())
    path = config_path or get_config_path()

    if not path.exists():
        return RecorderSettings(output_dir=fallback_dir, bitrate=DEFAULT_BITRATE)

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return RecorderSettings(output_dir=fallback_dir, bitrate=DEFAULT_BITRATE)

        saved_dir = raw.get("output_dir")
        output_dir = fallback_dir
        if isinstance(saved_dir, str) and saved_dir.strip():
            candidate = Path(saved_dir).expanduser()
            if candidate.exists() and candidate.is_dir():
                output_dir = str(candidate)

        saved_bitrate = raw.get("bitrate", DEFAULT_BITRATE)
        try:
            bitrate = validate_bitrate(saved_bitrate)
        except ValidationError:
            bitrate = DEFAULT_BITRATE

        return RecorderSettings(output_dir=output_dir, bitrate=bitrate)
    except (OSError, json.JSONDecodeError):
        return RecorderSettings(output_dir=fallback_dir, bitrate=DEFAULT_BITRATE)


def save_settings(settings: RecorderSettings, config_path: Path | None = None) -> bool:
    """Persist user settings to disk. Returns False if writing fails."""
    path = config_path or get_config_path()
    try:
        bitrate = validate_bitrate(settings.bitrate)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "output_dir": str(Path(settings.output_dir).expanduser()),
            "bitrate": bitrate,
        }
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return True
    except (OSError, ValidationError):
        return False
