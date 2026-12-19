"""Tests for FFmpeg command construction and AudioRecorder lifecycle."""

from __future__ import annotations

import io
import signal
import subprocess
import tempfile
import unittest
from pathlib import Path

from ignorecorder.errors import RecordingError, ValidationError
from ignorecorder.recorder import AudioRecorder, build_ffmpeg_command


class FakeProcess:
    """Minimal Popen double for testing recorder startup, stop, timeout, and failures."""

    def __init__(
        self,
        *,
        output_path: Path | None = None,
        write_valid_mp3: bool = True,
        stderr_bytes: bytes = b"",
        returncode: int = 0,
        stdin_fail: bool = False,
        hang_on_wait: bool = False,
    ) -> None:
        self.output_path = output_path
        self.write_valid_mp3 = write_valid_mp3
        self.returncode: int | None = None
        self._final_returncode = returncode
        self._stdin_fail = stdin_fail
        self._hang_on_wait = hang_on_wait
        self.written_stdin = bytearray()
        self.signals_received: list[int] = []
        self.killed = False
        self.stderr = io.BytesIO(stderr_bytes)
        self.stdin = self

    def write(self, data: bytes) -> int:
        if self._stdin_fail:
            raise OSError("Broken pipe")
        self.written_stdin.extend(data)
        return len(data)

    def flush(self) -> None:
        if self._stdin_fail:
            raise OSError("Broken pipe")

    def close(self) -> None:
        pass

    def poll(self) -> int | None:
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals_received.append(sig)

    def kill(self) -> None:
        self.killed = True
        self._hang_on_wait = False
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        if self._hang_on_wait:
            raise subprocess.TimeoutExpired(cmd="ffmpeg", timeout=timeout or 1)
        if self.output_path is not None and self.write_valid_mp3:
            self.output_path.write_bytes(b"ID3\x04\x00\x00" + b"\x00" * 2048)
        if self.returncode is None:
            self.returncode = self._final_returncode
        return self.returncode


class TestBuildFfmpegCommand(unittest.TestCase):
    def test_command_uses_absolute_output_path_and_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sample.mp3"
            cmd = build_ffmpeg_command(out, "alsa.monitor", bitrate="256k", duration=10, show_stats=True)

            self.assertEqual(cmd[0], "ffmpeg")
            self.assertIn("-stats", cmd)
            self.assertIn("alsa.monitor", cmd)
            self.assertIn("libmp3lame", cmd)
            self.assertIn("256k", cmd)
            self.assertIn("-t", cmd)
            self.assertIn("10", cmd)
            self.assertEqual(cmd[-1], str(out.resolve()))

    def test_command_rejects_invalid_inputs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "sample.mp3"
            with self.assertRaises(ValidationError):
                build_ffmpeg_command(out, "-bad-device")
            with self.assertRaises(ValidationError):
                build_ffmpeg_command(out, "alsa.monitor", bitrate="bad")
            with self.assertRaises(ValidationError):
                build_ffmpeg_command(out, "alsa.monitor", duration=-3)


class TestAudioRecorder(unittest.TestCase):
    def test_start_and_graceful_stop(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "ok.mp3"
            fake = FakeProcess(output_path=out, write_valid_mp3=True)

            recorder = AudioRecorder(popen_factory=lambda *a, **kw: fake)
            recorder.start(out, "alsa.monitor", bitrate="192k")

            self.assertTrue(recorder.is_running)
            self.assertTrue(recorder.has_active_session)

            # Prevent accidental simultaneous recording
            with self.assertRaises(RecordingError):
                recorder.start(out, "alsa.monitor")

            result = recorder.stop()
            self.assertEqual(bytes(fake.written_stdin), b"q\n")
            self.assertEqual(result.output_path, out.resolve())
            self.assertGreater(result.size_bytes, 0)
            self.assertFalse(recorder.has_active_session)

    def test_stop_falls_back_to_sigint_when_stdin_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "fallback.mp3"
            fake = FakeProcess(output_path=out, write_valid_mp3=True, stdin_fail=True)

            recorder = AudioRecorder(popen_factory=lambda *a, **kw: fake)
            recorder.start(out, "alsa.monitor")
            result = recorder.stop()

            self.assertIn(signal.SIGINT, fake.signals_received)
            self.assertGreater(result.size_bytes, 0)

    def test_stop_kills_hung_process_and_reports_error_on_empty_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "hung.mp3"
            fake = FakeProcess(
                output_path=out,
                write_valid_mp3=False,
                hang_on_wait=True,
                stderr_bytes=b"pulse: Connection refused\n",
            )

            recorder = AudioRecorder(popen_factory=lambda *a, **kw: fake)
            recorder.start(out, "alsa.monitor")

            with self.assertRaises(RecordingError) as ctx:
                recorder.stop(timeout=0.01)

            self.assertTrue(fake.killed)
            self.assertIn("pulse: Connection refused", str(ctx.exception))

    def test_start_raises_when_ffmpeg_binary_missing(self) -> None:
        def raise_not_found(*_args, **_kwargs):
            raise FileNotFoundError("ffmpeg")

        with tempfile.TemporaryDirectory() as tmp:
            recorder = AudioRecorder(popen_factory=raise_not_found)
            with self.assertRaises(RecordingError):
                recorder.start(Path(tmp) / "x.mp3", "alsa.monitor")

    def test_stop_without_active_session_raises(self) -> None:
        recorder = AudioRecorder()
        with self.assertRaises(RecordingError):
            recorder.stop()


if __name__ == "__main__":
    unittest.main()
