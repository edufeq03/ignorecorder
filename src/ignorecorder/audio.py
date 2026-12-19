"""PulseAudio / PipeWire device discovery and system dependency verification."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass

from ignorecorder.errors import AudioBackendError, DependencyError, ValidationError

REQUIRED_COMMANDS = ("pactl", "ffmpeg")
DEFAULT_PACTL_TIMEOUT = 5.0


@dataclass(frozen=True)
class AudioSource:
    """Represents a PulseAudio/PipeWire input or monitor source."""

    name: str
    is_monitor: bool
    state: str = ""

    @property
    def display_label(self) -> str:
        role = "System Audio" if self.is_monitor else "Input / Microphone"
        return f"{self.name} ({role})"


def check_system_dependencies(*, check_ffmpeg_support: bool = False) -> None:
    """Verify that required external CLI tools are available in PATH."""
    missing = [cmd for cmd in REQUIRED_COMMANDS if not shutil.which(cmd)]
    if missing:
        joined = ", ".join(missing)
        raise DependencyError(
            f"Missing required system dependencies: {joined}. "
            "On Debian/Ubuntu install them with: sudo apt install ffmpeg pulseaudio-utils"
        )

    if check_ffmpeg_support:
        check_ffmpeg_capabilities()


def check_ffmpeg_capabilities(timeout: float = DEFAULT_PACTL_TIMEOUT) -> None:
    """Verify that FFmpeg has PulseAudio input and libmp3lame MP3 encoder support."""
    try:
        devices = subprocess.run(
            ["ffmpeg", "-hide_banner", "-devices"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
        encoders = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise DependencyError(f"Failed to inspect FFmpeg capabilities: {exc}") from exc

    if "pulse" not in devices.stdout:
        raise DependencyError(
            "Installed FFmpeg does not include PulseAudio ('pulse') input support."
        )

    if "libmp3lame" not in encoders.stdout:
        raise DependencyError(
            "Installed FFmpeg does not include the 'libmp3lame' MP3 encoder."
        )


def validate_device_name(device: str) -> str:
    """Validate a PulseAudio/PipeWire source name before passing it to FFmpeg."""
    if not isinstance(device, str) or not device.strip():
        raise ValidationError("No audio device was selected.")

    cleaned = device.strip()
    if cleaned.startswith("-"):
        raise ValidationError(f"Invalid audio device name: '{cleaned}'.")
    if any(ch in cleaned for ch in ("\x00", "\n", "\r")):
        raise ValidationError("Audio device name contains invalid control characters.")

    return cleaned


def parse_pactl_sources(stdout: str) -> list[AudioSource]:
    """Parse the tabular output of `pactl list short sources`."""
    sources: list[AudioSource] = []
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            name = parts[1].strip()
            if not name:
                continue
            state = parts[4].strip() if len(parts) >= 5 else ""
            sources.append(
                AudioSource(
                    name=name,
                    is_monitor=name.endswith(".monitor"),
                    state=state,
                )
            )
    return sources


def list_audio_sources(timeout: float = DEFAULT_PACTL_TIMEOUT) -> list[AudioSource]:
    """Query PulseAudio/PipeWire for all available audio sources."""
    try:
        res = subprocess.run(
            ["pactl", "list", "short", "sources"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
    except FileNotFoundError as exc:
        raise DependencyError("`pactl` was not found in PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        raise AudioBackendError(
            "Timed out waiting for PulseAudio/PipeWire (`pactl`)."
        ) from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        suffix = f" ({detail})" if detail else ""
        raise AudioBackendError(
            f"Could not connect to the PulseAudio/PipeWire audio server{suffix}."
        ) from exc

    return parse_pactl_sources(res.stdout)


def get_default_monitor(timeout: float = DEFAULT_PACTL_TIMEOUT) -> str:
    """Detect the `.monitor` source corresponding to the system's default output sink."""
    try:
        res = subprocess.run(
            ["pactl", "get-default-sink"],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=True,
        )
        sink = res.stdout.strip()
        if sink:
            return f"{sink}.monitor"
    except FileNotFoundError as exc:
        raise DependencyError("`pactl` was not found in PATH.") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        # Fall back to enumerating sources below so we surface a clear backend error if needed.
        pass

    sources = list_audio_sources(timeout=timeout)
    for source in sources:
        if source.is_monitor:
            return source.name

    raise AudioBackendError(
        "No system audio monitor device (`.monitor`) was found. "
        "Ensure PulseAudio or PipeWire-Pulse is running and an output device is active."
    )
