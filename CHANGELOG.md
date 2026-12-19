# Changelog

All notable changes to **IgnoRecorder** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-18

### Added
- Modular Python package structure under `src/ignorecorder/` (`config`, `errors`, `files`, `audio`, `recorder`, `cli`, `gui`).
- Standard `pyproject.toml` packaging with `ignorecorder` CLI/GUI entry point and `python3 -m ignorecorder` support.
- Native GTK 3 desktop interface with live timer, separate output directory and filename fields, bitrate selector, recording indicator, and folder launcher.
- Overwrite confirmation dialog for custom filenames and automatic collision avoidance for timestamped filenames.
- Persistent user preferences (last output folder and MP3 bitrate) saved in `~/.config/ignorecorder/config.json`.
- Safe FFmpeg subprocess lifecycle handling with serialized session states (preventing concurrent starts during finalization), background `stderr` capture, graceful `q` shutdown, and MP3 stream integrity verification via header + `ffprobe`.
- Non-blocking GTK window close during active recordings so the MP3 trailer finishes saving without freezing the UI.
- Startup verification of FFmpeg `pulse` input and `libmp3lame` encoder support, plus CLI overwrite protection (`-f`/`--force`).
- Portable desktop entry template (`assets/ignorecorder.desktop.in`), custom application icon (`src/ignorecorder/assets/icon.png`), and installation script (`scripts/install-desktop.sh`).
- Automated `unittest` suite covering configuration, path/filename sanitization, PulseAudio parsing, FFmpeg lifecycle, CLI exit codes, and synthetic MP3 integrity.
- Bilingual documentation (`README.md`, `README.pt-BR.md`), `LICENSE` (MIT), `CONTRIBUTING.md`, `SECURITY.md`, and `.gitignore`.
