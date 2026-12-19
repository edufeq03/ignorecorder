# Contributing to IgnoRecorder

Thank you for your interest in contributing to **IgnoRecorder** (an **Ignotec Lab** open-source project).

## Engineering Principles

Please keep these principles in mind when proposing changes:

1. **Simplicity and low resource usage** — Avoid unnecessary abstractions or third-party Python dependencies.
2. **Stability first** — Do not add features that risk breaking audio capture reliability.
3. **Honest platform support** — Only claim support for operating systems and audio backends that have been tested on real environments.
4. **Clear error messages** — Users should immediately understand what went wrong and how to fix it.

## Development Setup

```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e .
```

## Running Automated Tests

All unit and hardware-independent integration tests use Python's standard `unittest` framework:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Manual Hardware Test Checklist

Because PulseAudio/PipeWire audio loopback and GTK 3 UI behavior require a live desktop session with audio devices, verify the following manually on a real Linux desktop before releasing or submitting major changes:

1. **GUI launch:** Run `ignorecorder` and confirm the window opens with the default `.monitor` source selected.
2. **System audio capture:** Play audio in a browser or media player, start recording for 5–10 seconds, click **Stop & Save**, and play back the generated `.mp3` file to verify audible sound and accurate duration.
3. **Control locking:** Confirm that device selector, bitrate, output folder, filename, and helper buttons are disabled while recording and re-enabled afterward.
4. **Custom filename overwrite:** Enter an existing custom filename, click **Start Recording**, and confirm the overwrite confirmation dialog appears.
5. **Close while recording:** Start recording and close the window via the window manager (`X` button); confirm the MP3 file is finalized cleanly and not left empty (`0 bytes`).
6. **CLI interactive & timed modes:** Run `ignorecorder --cli` (stop with `Ctrl+C`) and `ignorecorder -d 5 -o /tmp/test_clip.mp3`, verifying valid MP3 playback in both cases.
7. **Desktop shortcut:** Run `./scripts/install-desktop.sh` and launch **IgnoRecorder** from the application menu / desktop.

## Pull Requests

- Keep commits focused and descriptive.
- Update documentation (`README.md`, `README.pt-BR.md`, `CHANGELOG.md`) when user-facing behavior changes.
- Ensure no personal paths, audio files, or credentials are included in your diff.
