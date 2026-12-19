"""Tests for CLI argument parsing and error exit codes."""

from __future__ import annotations

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from ignorecorder.audio import AudioSource
from ignorecorder.cli import main
from ignorecorder.errors import DependencyError


class TestCli(unittest.TestCase):
    def test_list_devices_outputs_sources(self) -> None:
        sources = [
            AudioSource("sink0.monitor", is_monitor=True),
            AudioSource("mic0", is_monitor=False),
        ]
        buf = io.StringIO()
        with (
            patch("ignorecorder.cli.check_system_dependencies"),
            patch("ignorecorder.cli.list_audio_sources", return_value=sources),
            redirect_stdout(buf),
        ):
            code = main(["--list-devices"])

        self.assertEqual(code, 0)
        output = buf.getvalue()
        self.assertIn("sink0.monitor [SYSTEM AUDIO]", output)
        self.assertIn("mic0", output)

    def test_missing_dependency_returns_exit_code_1(self) -> None:
        err_buf = io.StringIO()
        with (
            patch("ignorecorder.cli.check_system_dependencies", side_effect=DependencyError("Missing ffmpeg")),
            redirect_stderr(err_buf),
        ):
            code = main(["--cli"])

        self.assertEqual(code, 1)
        self.assertIn("Missing ffmpeg", err_buf.getvalue())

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


if __name__ == "__main__":
    unittest.main()
