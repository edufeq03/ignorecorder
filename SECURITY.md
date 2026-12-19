# Security Policy

## Supported Versions

Security fixes are provided for the latest release on the default branch.

| Version | Supported |
| ------- | --------- |
| 1.0.x   | Yes       |

## Security Design Notes

- IgnoRecorder runs **entirely offline** and makes no network connections.
- External tools (`pactl`, `ffmpeg`, `xdg-open`) are invoked strictly via argument lists (`shell=False`) with validated inputs (bitrates, durations, device names, and sanitized filenames).
- Output paths passed to `ffmpeg` are resolved to absolute paths so filenames starting with `-` cannot be interpreted as command flags.
- User settings are stored locally under `$XDG_CONFIG_HOME/ignorecorder/config.json` (or `~/.config/ignorecorder/config.json`).

## Reporting a Vulnerability

If you discover a security vulnerability, please **do not** open a public issue with exploit details.

Instead, report it privately via GitHub Security Advisories on the repository (or contact the Ignotec maintainers directly) with:

- A clear description of the vulnerability and potential impact.
- Steps to reproduce the issue.
- Affected version and Linux environment details.

We will acknowledge your report and work on a fix before public disclosure.
