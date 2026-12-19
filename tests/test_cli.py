"""Tests for CLI argument parsing, dependency checks, overwrite protection, and exit codes."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from ignorecorder.audio import AudioSource
from ignorecorder.cli import confirm_cli_overwrite, main
from ignorecorder.errors import DependencyError, ValidationError


class TestCli(unittest.TestCase):
    def test_list_devices_outputs_sources(self) -> None:
        sources = [
            AudioSource("sink0.monitor", is_monitor=True),
            AudioSource("mic0", is_monitor=False),
        ]
        buf = io.StringIO()
        with (
            patch("ignorecorder.cli.check_system_dependencies") as mock_deps,
            patch("ignorecorder.cli.list_audio_sources", return_value=sources),
            redirect_stdout(buf),
        ):
            code = main(["--list-devices"])

        self.assertEqual(code, 0)
        mock_deps.assert_called_once_with(check_ffmpeg_support=False)
        output = buf.getvalue()
        self.assertIn("sink0.monitor [SYSTEM AUDIO]", output)
        self.assertIn("mic0", output)

    def test_cli_checks_ffmpeg_capabilities_on_startup(self) -> None:
        err_buf = io.StringIO()
        with (
            patch(
                "ignorecorder.cli.check_system_dependencies",
                side_effect=DependencyError("Missing libmp3lame"),
            ) as mock_deps,
            redirect_stderr(err_buf),
        ):
            code = main(["--cli"])

        self.assertEqual(code, 1)
        mock_deps.assert_called_once_with(check_ffmpeg_support=True)
        self.assertIn("Missing libmp3lame", err_buf.getvalue())

    def test_invalid_bitrate_returns_exit_code_1(self) -> None:
        err_buf = io.StringIO()
        with (
            patch("ignorecorder.cli.check_system_dependencies"),
            redirect_stderr(err_buf),
        ):
            code = main(["--cli", "--bitrate", "invalid"])

        self.assertEqual(code, 1)
        self.assertIn("Invalid bitrate", err_buf.getvalue())

    def test_invalid_duration_returns_exit_code_1(self) -> None:
        err_buf = io.StringIO()
        with (
            patch("ignorecorder.cli.check_system_dependencies"),
            redirect_stderr(err_buf),
        ):
            code = main(["--cli", "--duration", "0"])

        self.assertEqual(code, 1)
        self.assertIn("positive integer", err_buf.getvalue())

    def test_cli_refuses_overwrite_without_force_in_non_tty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / "existing.mp3"
            existing.write_bytes(b"ID3test")

            err_buf = io.StringIO()
            with (
                patch("ignorecorder.cli.check_system_dependencies"),
                patch("ignorecorder.cli.get_default_monitor", return_value="sink.monitor"),
                patch("ignorecorder.cli.sys.stdin.isatty", return_value=False),
                patch("ignorecorder.cli.run_cli_recording") as mock_record,
                redirect_stderr(err_buf),
            ):
                code = main(["-o", str(existing)])

            self.assertEqual(code, 1)
            mock_record.assert_not_called()
            self.assertIn("--force", err_buf.getvalue())

    def test_cli_allows_overwrite_with_force_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / "existing.mp3"
            existing.write_bytes(b"ID3test")

            with (
                patch("ignorecorder.cli.check_system_dependencies"),
                patch("ignorecorder.cli.get_default_monitor", return_value="sink.monitor"),
                patch("ignorecorder.cli.run_cli_recording", return_value=0) as mock_record,
            ):
                code = main(["-o", str(existing), "--force"])

            self.assertEqual(code, 0)
            mock_record.assert_called_once()

    def test_confirm_cli_overwrite_interactive_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            existing = Path(tmp) / "clip.mp3"
            existing.write_bytes(b"ID3test")

            with patch("ignorecorder.cli.sys.stdin.isatty", return_value=True):
                with patch("builtins.input", return_value="n"):
                    self.assertFalse(confirm_cli_overwrite(existing, force=False))
                with patch("builtins.input", return_value="y"):
                    self.assertTrue(confirm_cli_overwrite(existing, force=False))

            with patch("ignorecorder.cli.sys.stdin.isatty", return_value=False):
                with self.assertRaises(ValidationError):
                    confirm_cli_overwrite(existing, force=False)


if __name__ == "__main__":
    unittest.main()
