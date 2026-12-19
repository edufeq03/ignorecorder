<p align="center">
  <img src="src/ignorecorder/assets/icon.png" alt="IgnoRecorder icon" width="120" />
</p>

# IgnoRecorder

> **Language:** English | [Português (Brasil)](README.pt-BR.md)

**IgnoRecorder** is a lightweight, open-source Linux application developed in **Ignotec Lab** that captures internal system audio (loopback/monitor) and encodes it directly to MP3 using a native GTK 3 desktop interface or a command-line interface (CLI).

---

## Problem It Solves

Recording audio played by the computer itself on Linux often requires configuring complex DAWs, routing audio manually, or remembering long `pactl` and `ffmpeg` commands. IgnoRecorder solves this by automatically detecting the default system audio monitor source (`.monitor`) and providing a focused, low-overhead interface to capture clean MP3 files directly—without third-party Python packages, background daemons, or network access.

---

## Features

- **Automatic system audio detection:** Finds the active PulseAudio or PipeWire-Pulse `.monitor` source automatically.
- **Native GTK 3 desktop interface:**
  - Live recording timer (`HH:MM:SS`) and visual recording indicator.
  - Separate **Output folder** and **File name** fields with folder picker and timestamp generator.
  - Selectable MP3 bitrate (`128k`, `192k`, `256k`, `320k`).
  - Prevention of accidental overlapping recordings and overwrite confirmation for custom filenames.
  - Clear completion feedback with file size and one-click **Open Folder**.
  - Remembers last output directory and bitrate in `~/.config/ignorecorder/config.json`.
- **Full CLI mode:** Record interactively (`Ctrl+C` to stop cleanly) or for a fixed duration (`-d`).
- **Safe MP3 finalization:** Sends a graceful stop command to FFmpeg so the MP3 stream is flushed and validated before completing.
- **100% local and offline:** Zero telemetry, zero network requests.

---

## Screenshots

> *Add a screenshot of the main GTK 3 window at `docs/screenshots/main-window.png` before publishing.*

<!--
![IgnoRecorder main window](docs/screenshots/main-window.png)
-->

---

## Requirements

### Supported Platform
- **Operating System:** Linux desktop with **PulseAudio** or **PipeWire** (`pipewire-pulse`).
- **Tested Environment:** Ubuntu 24.04 LTS (Python 3.12, GTK 3.24, FFmpeg 6.1, `pactl` 16.1).
- *Windows and macOS are not currently supported.*

### System Dependencies
- Python `>= 3.10`
- `ffmpeg` built with `pulse` input device and `libmp3lame` encoder
- `pactl` (`pulseaudio-utils`)
- For the desktop GUI: `python3-gi` and `gir1.2-gtk-3.0`
- Optional: `xdg-utils` (`xdg-open`) for the **Open Folder** button

#### Installing system dependencies (Debian / Ubuntu)
```bash
sudo apt update
sudo apt install -y ffmpeg pulseaudio-utils python3-gi gir1.2-gtk-3.0 python3-venv xdg-utils
```

#### Installing system dependencies (Fedora)
```bash
sudo dnf install -y ffmpeg pulseaudio-utils python3-gobject gtk3 xdg-utils
```

#### Installing system dependencies (Arch Linux)
```bash
sudo pacman -S --needed ffmpeg libpulse python-gobject gtk3 xdg-utils
```

---

## Installation

Because the desktop interface relies on the system-installed `PyGObject` (`gi`) and GTK 3 libraries, create the virtual environment with `--system-site-packages`:

```bash
git clone https://github.com/edufeq03/ignorecorder.git
cd ignorecorder

python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install .
```

### Optional: Install Desktop & Application Menu Shortcut
After installing the package, generate a portable `.desktop` launcher for your user:

```bash
./scripts/install-desktop.sh
```

If you installed into a virtual environment and want the shortcut to launch without activating it manually:

```bash
./scripts/install-desktop.sh "$(pwd)/.venv/bin/ignorecorder"
```

### Note on Standalone Binaries (PyInstaller)
PyInstaller bundles are intentionally not distributed by default. GTK 3 and GObject Introspection (`PyGObject`) rely on distro-specific shared libraries, typelibs, and system themes, making generic PyInstaller binaries fragile across Linux distributions. In addition, bundling FFmpeg binaries would introduce separate GPL/LGPL redistribution obligations. Installing via `pyproject.toml` against system packages is simpler, smaller, and more reliable.

---

## Usage

### Graphical Interface (Default)
```bash
ignorecorder
```
Or via Python module execution:
```bash
python3 -m ignorecorder
```

### Command-Line Interface (CLI)
List available audio sources:
```bash
ignorecorder --list-devices
```

Record system audio interactively until `Ctrl+C`:
```bash
ignorecorder --cli
```

Record for 30 seconds to a specific MP3 file at 320 kbps:
```bash
ignorecorder -d 30 -b 320k -o ~/Music/sample.mp3
```

Record from a specific PulseAudio/PipeWire source:
```bash
ignorecorder --cli --device alsa_output.pci-0000_00_1b.0.analog-stereo.monitor
```

Show all CLI options:
```bash
ignorecorder --help
```

---

## Known Limitations

- **Linux only:** Depends on `pactl`, FFmpeg's `pulse` demuxer, and GTK 3. Not tested on Windows or macOS.
- **No dynamic sink switching mid-recording:** If the system output changes (e.g., speakers to Bluetooth headphones) during an active recording, FFmpeg continues capturing the initially selected `.monitor` source.
- **Single source per session:** Records one selected source at a time (does not mix system audio and microphone simultaneously).
- **Requires `libmp3lame` in FFmpeg:** Minimal FFmpeg builds without `libmp3lame` cannot encode MP3.

---

## Technologies Used

- **Python 3.10+** (standard library only for the core and CLI)
- **PyGObject / GTK 3** for the native desktop UI
- **PulseAudio / PipeWire (`pactl`)** for audio source discovery
- **FFmpeg (`pulse` + `libmp3lame`)** for real-time audio capture and MP3 encoding

---

## Running Tests

Automated tests do not require physical audio hardware and use Python's standard `unittest` module:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for the manual hardware test checklist.

---

## Contributing

Contributions, bug reports, and documentation improvements are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request.

---

## Security

To report a security issue, please review [SECURITY.md](SECURITY.md).

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

*Developed as part of **Ignotec Lab** — practical open-source software engineering.*
