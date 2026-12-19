"""FFmpeg subprocess lifecycle controller for system audio capture and MP3 encoding."""

from __future__ import annotations

import collections
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ignorecorder.audio import validate_device_name
from ignorecorder.config import DEFAULT_BITRATE, validate_bitrate, validate_duration
from ignorecorder.errors import RecordingError
from ignorecorder.files import verify_mp3_file

_STATE_IDLE = "idle"
_STATE_RECORDING = "recording"
_STATE_STOPPING = "stopping"


@dataclass(frozen=True)
class RecordingResult:
    """Summary of a completed recording session."""

    output_path: Path
    size_bytes: int
    duration_seconds: float
    return_code: int


def build_ffmpeg_command(
    output_path: Path,
    device: str,
    bitrate: str = DEFAULT_BITRATE,
    duration: int | None = None,
    *,
    show_stats: bool = False,
) -> list[str]:
    """Build a safe, validated FFmpeg command line for PulseAudio-to-MP3 capture."""
    clean_device = validate_device_name(device)
    clean_bitrate = validate_bitrate(bitrate)
    clean_duration = validate_duration(duration)
    resolved_output = output_path.resolve()

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel", "error",
    ]
    if show_stats:
        cmd.append("-stats")

    cmd.extend([
        "-f", "pulse",
        "-i", clean_device,
        "-acodec", "libmp3lame",
        "-b:a", clean_bitrate,
    ])
    if clean_duration is not None:
        cmd.extend(["-t", str(clean_duration)])

    cmd.append(str(resolved_output))
    return cmd


class AudioRecorder:
    """Manages a single FFmpeg recording process safely without overlapping sessions."""

    def __init__(
        self,
        popen_factory: Callable[..., subprocess.Popen] = subprocess.Popen,
        verifier: Callable[[Path], int] = verify_mp3_file,
    ):
        self._popen_factory = popen_factory
        self._verifier = verifier
        self._lock = threading.Lock()
        self._state: str = _STATE_IDLE
        self._process: subprocess.Popen | None = None
        self._output_path: Path | None = None
        self._started_at: float = 0.0
        self._stderr_lines: collections.deque[str] = collections.deque(maxlen=50)
        self._stderr_thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return (
                self._state == _STATE_RECORDING
                and self._process is not None
                and self._process.poll() is None
            )

    @property
    def is_stopping(self) -> bool:
        with self._lock:
            return self._state == _STATE_STOPPING

    @property
    def has_active_session(self) -> bool:
        with self._lock:
            return self._state != _STATE_IDLE

    @property
    def output_path(self) -> Path | None:
        with self._lock:
            return self._output_path

    @property
    def elapsed_seconds(self) -> float:
        with self._lock:
            if self._state == _STATE_IDLE or self._process is None:
                return 0.0
            return max(0.0, time.monotonic() - self._started_at)

    @property
    def last_error(self) -> str:
        with self._lock:
            return "\n".join(self._stderr_lines).strip()

    def _drain_stderr(self, stream) -> None:
        try:
            for raw_line in iter(stream.readline, b""):
                text = raw_line.decode("utf-8", errors="replace").strip()
                if text:
                    with self._lock:
                        self._stderr_lines.append(text)
        except (OSError, ValueError):
            pass
        finally:
            try:
                stream.close()
            except OSError:
                pass

    def start(
        self,
        output_path: Path,
        device: str,
        bitrate: str = DEFAULT_BITRATE,
        duration: int | None = None,
        *,
        show_stats: bool = False,
        capture_stderr: bool = True,
    ) -> Path:
        """Start recording system audio to `output_path`."""
        cmd = build_ffmpeg_command(
            output_path=output_path,
            device=device,
            bitrate=bitrate,
            duration=duration,
            show_stats=show_stats,
        )
        resolved_output = output_path.resolve()

        with self._lock:
            if self._state == _STATE_STOPPING:
                raise RecordingError("Previous recording is still finalizing. Please wait.")
            if self._state != _STATE_IDLE or self._process is not None:
                raise RecordingError("A recording session is already in progress.")

            self._stderr_lines.clear()
            stderr_target = subprocess.PIPE if capture_stderr else None

            try:
                proc = self._popen_factory(
                    cmd,
                    stdin=subprocess.PIPE,
                    stderr=stderr_target,
                    start_new_session=True,
                )
            except FileNotFoundError as exc:
                raise RecordingError("`ffmpeg` executable was not found.") from exc
            except OSError as exc:
                raise RecordingError(f"Failed to start FFmpeg: {exc}") from exc

            self._process = proc
            self._output_path = resolved_output
            self._started_at = time.monotonic()
            self._state = _STATE_RECORDING

            if capture_stderr and proc.stderr is not None:
                self._stderr_thread = threading.Thread(
                    target=self._drain_stderr,
                    args=(proc.stderr,),
                    daemon=True,
                )
                self._stderr_thread.start()
            else:
                self._stderr_thread = None

        return resolved_output

    def poll(self) -> int | None:
        """Check whether the underlying FFmpeg process has exited."""
        with self._lock:
            if self._process is None:
                return None
            return self._process.poll()

    def wait(self) -> RecordingResult:
        """Wait for a timed or externally stopped recording to finish and validate output."""
        with self._lock:
            if self._state == _STATE_STOPPING:
                raise RecordingError("Recording is already being finalized.")
            proc = self._process
        if proc is None:
            raise RecordingError("No recording session is currently active.")
        proc.wait()
        return self._finalize(send_quit=False, timeout=5.0)

    def stop(self, timeout: float = 5.0) -> RecordingResult:
        """Gracefully stop the active recording, flush the MP3 trailer, and verify the file."""
        return self._finalize(send_quit=True, timeout=timeout)

    def _finalize(self, *, send_quit: bool, timeout: float) -> RecordingResult:
        with self._lock:
            if self._state == _STATE_STOPPING:
                raise RecordingError("Recording is already being finalized.")
            if self._state != _STATE_RECORDING or self._process is None or self._output_path is None:
                raise RecordingError("No recording session is currently active.")

            # Keep session locked in _STATE_STOPPING until FFmpeg exits and validation completes.
            self._state = _STATE_STOPPING
            proc = self._process
            output_path = self._output_path
            started_at = self._started_at
            stderr_thread = self._stderr_thread

        try:
            if send_quit and proc.poll() is None:
                try:
                    if proc.stdin is not None:
                        proc.stdin.write(b"q\n")
                        proc.stdin.flush()
                        proc.stdin.close()
                except OSError:
                    try:
                        proc.send_signal(signal.SIGINT)
                    except OSError:
                        pass

                try:
                    proc.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            else:
                if proc.stdin is not None:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass
                if proc.poll() is None:
                    proc.wait(timeout=timeout)

            if stderr_thread is not None:
                stderr_thread.join(timeout=1.0)

            duration = max(0.0, time.monotonic() - started_at)
            return_code = proc.returncode if proc.returncode is not None else -1
            error_detail = self.last_error

            try:
                size_bytes = self._verifier(output_path)
            except RecordingError as exc:
                if error_detail:
                    raise RecordingError(f"{exc} FFmpeg details: {error_detail}") from exc
                raise

            if return_code not in (0, 255) and error_detail:
                raise RecordingError(f"FFmpeg exited with code {return_code}: {error_detail}")

            return RecordingResult(
                output_path=output_path,
                size_bytes=size_bytes,
                duration_seconds=duration,
                return_code=return_code,
            )
        finally:
            with self._lock:
                self._process = None
                self._stderr_thread = None
                self._state = _STATE_IDLE
