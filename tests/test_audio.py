"""Tests for PulseAudio/PipeWire discovery and dependency verification."""

from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from ignorecorder.audio import (
    AudioSource,
    check_ffmpeg_capabilities,
    check_system_dependencies,
    get_default_monitor,
    list_audio_sources,
    parse_pactl_sources,
    validate_device_name,
)
from ignorecorder.errors import AudioBackendError, DependencyError, ValidationError


SAMPLE_PACTL_SOURCES = (
    "42\talsa_output.pci-0000_00_1b.0.analog-stereo.monitor\tPipeWire\ts32le 2ch 48000Hz\tRUNNING\n"
    "43\talsa_input.pci-0000_00_1b.0.analog-stereo\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED\n"
)


class TestAudioDiscovery(unittest.TestCase):
    def test_parse_pactl_sources(self) -> None:
        sources = parse_pactl_sources(SAMPLE_PACTL_SOURCES)
        self.assertEqual(len(sources), 2)
        self.assertEqual(
            sources[0],
            AudioSource(
                name="alsa_output.pci-0000_00_1b.0.analog-stereo.monitor",
                is_monitor=True,
                state="RUNNING",
            ),
        )
        self.assertFalse(sources[1].is_monitor)
        self.assertIn("System Audio", sources[0].display_label)
        self.assertIn("Microphone", sources[1].display_label)

    def test_validate_device_name(self) -> None:
        self.assertEqual(validate_device_name("alsa_output.monitor"), "alsa_output.monitor")
        for bad in ("", "   ", "-flag", "bad\ndevice", "bad\x00device"):
            with self.subTest(device=bad):
                with self.assertRaises(ValidationError):
                    validate_device_name(bad)

    def test_check_system_dependencies_missing(self) -> None:
        with patch("ignorecorder.audio.shutil.which", side_effect=lambda cmd: None if cmd == "ffmpeg" else "/usr/bin/pactl"):
            with self.assertRaises(DependencyError) as ctx:
                check_system_dependencies()
            self.assertIn("ffmpeg", str(ctx.exception))

    def test_check_ffmpeg_capabilities_missing_pulse(self) -> None:
        def fake_run(cmd, **_kwargs):
            if "-devices" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=" DE alsa\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=" A....D libmp3lame\n", stderr="")

        with patch("ignorecorder.audio.subprocess.run", side_effect=fake_run):
            with self.assertRaises(DependencyError) as ctx:
                check_ffmpeg_capabilities()
            self.assertIn("pulse", str(ctx.exception).lower())

    def test_check_ffmpeg_capabilities_missing_libmp3lame(self) -> None:
        def fake_run(cmd, **_kwargs):
            if "-devices" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=" DE pulse\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=" A....D aac\n", stderr="")

        with patch("ignorecorder.audio.subprocess.run", side_effect=fake_run):
            with self.assertRaises(DependencyError) as ctx:
                check_ffmpeg_capabilities()
            self.assertIn("libmp3lame", str(ctx.exception))

    def test_list_audio_sources_backend_failure(self) -> None:
        err = subprocess.CalledProcessError(1, ["pactl"], stderr="Connection refused")
        with patch("ignorecorder.audio.subprocess.run", side_effect=err):
            with self.assertRaises(AudioBackendError) as ctx:
                list_audio_sources()
            self.assertIn("Connection refused", str(ctx.exception))

    def test_get_default_monitor_from_default_sink(self) -> None:
        mock_res = subprocess.CompletedProcess(
            args=["pactl", "get-default-sink"],
            returncode=0,
            stdout="alsa_output.pci-0000_00_1b.0.analog-stereo\n",
            stderr="",
        )
        with patch("ignorecorder.audio.subprocess.run", return_value=mock_res):
            self.assertEqual(
                get_default_monitor(),
                "alsa_output.pci-0000_00_1b.0.analog-stereo.monitor",
            )

    def test_get_default_monitor_falls_back_to_source_list(self) -> None:
        def fake_run(cmd, **_kwargs):
            if cmd == ["pactl", "get-default-sink"]:
                raise subprocess.CalledProcessError(1, cmd, stderr="unsupported")
            return subprocess.CompletedProcess(cmd, 0, stdout=SAMPLE_PACTL_SOURCES, stderr="")

        with patch("ignorecorder.audio.subprocess.run", side_effect=fake_run):
            self.assertEqual(
                get_default_monitor(),
                "alsa_output.pci-0000_00_1b.0.analog-stereo.monitor",
            )

    def test_get_default_monitor_raises_when_no_monitor_exists(self) -> None:
        only_mic = "43\talsa_input.mic\tPipeWire\ts16le 1ch 44100Hz\tIDLE\n"

        def fake_run(cmd, **_kwargs):
            if cmd == ["pactl", "get-default-sink"]:
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=only_mic, stderr="")

        with patch("ignorecorder.audio.subprocess.run", side_effect=fake_run):
            with self.assertRaises(AudioBackendError):
                get_default_monitor()


if __name__ == "__main__":
    unittest.main()
