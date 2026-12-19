"""Tests for filename sanitization, directory handling, and MP3 verification."""

from __future__ import annotations

import datetime
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ignorecorder.errors import RecordingError, ValidationError
from ignorecorder.files import (
    format_file_size,
    generate_default_filename,
    has_valid_mp3_header,
    probe_mp3_with_ffprobe,
    resolve_cli_output_path,
    resolve_output_path,
    sanitize_filename,
    verify_mp3_file,
)


class TestFileNamingAndPaths(unittest.TestCase):
    def test_generate_default_filename_format(self) -> None:
        dt = datetime.datetime(2026, 12, 18, 22, 30, 45)
        self.assertEqual(generate_default_filename(dt), "system_audio_20261218_223045.mp3")

    def test_sanitize_filename_appends_mp3_and_normalizes(self) -> None:
        self.assertEqual(sanitize_filename("meeting"), "meeting.mp3")
        self.assertEqual(sanitize_filename("meeting.MP3"), "meeting.MP3")
        self.assertEqual(sanitize_filename("  podcast  "), "podcast.mp3")
        self.assertEqual(sanitize_filename("-leading-dash"), "_-leading-dash.mp3")

    def test_sanitize_filename_rejects_traversal_and_invalid_names(self) -> None:
        for bad in ("../evil.mp3", "sub/file.mp3", "sub\\file.mp3", ".", "..", ".mp3", "bad\x00name"):
            with self.subTest(name=bad):
                with self.assertRaises(ValidationError):
                    sanitize_filename(bad)

    def test_resolve_output_path_creates_missing_directories(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            nested = Path(tmp) / "a" / "b" / "c"
            self.assertFalse(nested.exists())

            out = resolve_output_path(nested, "demo")
            self.assertTrue(nested.is_dir())
            self.assertEqual(out, (nested / "demo.mp3").resolve())

    def test_resolve_output_path_rejects_file_as_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            file_path = Path(tmp) / "not_a_dir"
            file_path.write_text("hello", encoding="utf-8")

            with self.assertRaises(ValidationError):
                resolve_output_path(file_path, "demo.mp3")

    def test_auto_collision_generates_unique_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            first = folder / "system_audio_20261218_100000.mp3"
            first.write_bytes(b"ID3test")

            second = resolve_output_path(folder, first.name, avoid_auto_collision=True)
            self.assertEqual(second.name, "system_audio_20261218_100000_1.mp3")

    def test_resolve_cli_output_path_creates_parent_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "clip"
            resolved = resolve_cli_output_path(str(target), create_dir=True)
            self.assertTrue(resolved.parent.is_dir())
            self.assertEqual(resolved.name, "clip.mp3")

    def test_format_file_size(self) -> None:
        self.assertEqual(format_file_size(5120), "5.0 KB")
        self.assertEqual(format_file_size(2 * 1024 * 1024), "2.00 MB")


class TestMp3Integrity(unittest.TestCase):
    def test_has_valid_mp3_header(self) -> None:
        self.assertTrue(has_valid_mp3_header(b"ID3\x04\x00\x00"))
        # MPEG-1 Layer III frame sync: 0xFF 0xFB
        self.assertTrue(has_valid_mp3_header(b"\xff\xfb\x90\x00"))
        self.assertFalse(has_valid_mp3_header(b""))
        self.assertFalse(has_valid_mp3_header(b"NOT_AN_MP3_FILE"))

    def test_verify_mp3_file_rejects_missing_empty_and_corrupted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)

            with self.assertRaises(RecordingError):
                verify_mp3_file(base / "missing.mp3")

            empty = base / "empty.mp3"
            empty.write_bytes(b"")
            with self.assertRaises(RecordingError):
                verify_mp3_file(empty)

            corrupt = base / "corrupt.mp3"
            corrupt.write_bytes(b"plain text not mp3")
            with self.assertRaises(RecordingError):
                verify_mp3_file(corrupt)

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe not installed")
    def test_verify_mp3_file_rejects_fake_id3_header_with_corrupt_stream(self) -> None:
        """Header-only spoofed MP3 files must fail real ffprobe stream verification."""
        with tempfile.TemporaryDirectory() as tmp:
            fake_mp3 = Path(tmp) / "fake.mp3"
            fake_mp3.write_bytes(b"ID3\x04\x00\x00" + b"\x00" * 512)

            with self.assertRaises(RecordingError) as ctx:
                verify_mp3_file(fake_mp3)
            self.assertIn("integrity", str(ctx.exception).lower())

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_verify_real_synthetic_mp3_generated_by_ffmpeg(self) -> None:
        """Generate a genuine 1-second MP3 via FFmpeg lavfi without audio hardware."""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "synthetic.mp3"
            res = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-hide_banner",
                    "-loglevel", "error",
                    "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=1",
                    "-acodec", "libmp3lame",
                    "-b:a", "192k",
                    str(out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr)

            size = verify_mp3_file(out, check_stream=True)
            self.assertGreater(size, 1000)
            self.assertTrue(probe_mp3_with_ffprobe(out))


if __name__ == "__main__":
    unittest.main()
