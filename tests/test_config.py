"""Tests for configuration validation and settings persistence."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ignorecorder.config import (
    DEFAULT_BITRATE,
    RecorderSettings,
    load_settings,
    save_settings,
    validate_bitrate,
    validate_duration,
)
from ignorecorder.errors import ValidationError


class TestConfigValidation(unittest.TestCase):
    def test_validate_bitrate_accepts_valid_values(self) -> None:
        self.assertEqual(validate_bitrate("128k"), "128k")
        self.assertEqual(validate_bitrate(" 192K "), "192k")
        self.assertEqual(validate_bitrate("320k"), "320k")

    def test_validate_bitrate_rejects_invalid_values(self) -> None:
        for bad in ("", "192", "16k", "512k", "-192k", "192k;rm -rf /", "abc"):
            with self.subTest(bitrate=bad):
                with self.assertRaises(ValidationError):
                    validate_bitrate(bad)

    def test_validate_duration(self) -> None:
        self.assertIsNone(validate_duration(None))
        self.assertEqual(validate_duration(1), 1)
        self.assertEqual(validate_duration(3600), 3600)

        for bad in (0, -5, True, False):
            with self.subTest(duration=bad):
                with self.assertRaises(ValidationError):
                    validate_duration(bad)  # type: ignore[arg-type]


class TestSettingsPersistence(unittest.TestCase):
    def test_save_and_load_settings_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            out_dir = base / "recordings"
            out_dir.mkdir()
            config_file = base / "cfg" / "config.json"

            saved = save_settings(
                RecorderSettings(output_dir=str(out_dir), bitrate="256k"),
                config_path=config_file,
            )
            self.assertTrue(saved)
            self.assertTrue(config_file.exists())

            loaded = load_settings(default_dir=base, config_path=config_file)
            self.assertEqual(loaded.output_dir, str(out_dir))
            self.assertEqual(loaded.bitrate, "256k")

    def test_load_settings_falls_back_on_corrupted_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config_file = base / "config.json"
            config_file.write_text("{not valid json", encoding="utf-8")

            loaded = load_settings(default_dir=base, config_path=config_file)
            self.assertEqual(loaded.output_dir, str(base.resolve()))
            self.assertEqual(loaded.bitrate, DEFAULT_BITRATE)

    def test_load_settings_ignores_nonexistent_dir_and_bad_bitrate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            config_file = base / "config.json"
            config_file.write_text(
                '{"output_dir": "/path/that/does/not/exist/xyz", "bitrate": "999k"}',
                encoding="utf-8",
            )

            loaded = load_settings(default_dir=base, config_path=config_file)
            self.assertEqual(loaded.output_dir, str(base.resolve()))
            self.assertEqual(loaded.bitrate, DEFAULT_BITRATE)


if __name__ == "__main__":
    unittest.main()
