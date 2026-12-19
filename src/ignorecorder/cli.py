"""Command-line interface and application entry point for IgnoRecorder."""

from __future__ import annotations

import argparse
import signal
import sys
import time
from pathlib import Path
from typing import Sequence

from ignorecorder import __version__
from ignorecorder.audio import (
    check_system_dependencies,
    get_default_monitor,
    list_audio_sources,
)
from ignorecorder.config import (
    DEFAULT_BITRATE,
    validate_bitrate,
    validate_duration,
)
from ignorecorder.errors import IgnoRecorderError, ValidationError
from ignorecorder.files import format_file_size, resolve_cli_output_path
from ignorecorder.recorder import AudioRecorder


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for IgnoRecorder."""
    parser = argparse.ArgumentParser(
        prog="ignorecorder",
        description="Capture Linux system audio (PulseAudio/PipeWire) directly to MP3.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run directly in the terminal without opening the graphical interface.",
    )
    parser.add_argument(
        "-o", "--output",
        help="Output MP3 file path (implies --cli).",
    )
    parser.add_argument(
        "-d", "--duration",
        type=int,
        help="Recording duration in seconds (implies --cli).",
    )
    parser.add_argument(
        "-b", "--bitrate",
        default=DEFAULT_BITRATE,
        help=f"MP3 bitrate, e.g. 128k, 192k, 256k, 320k (default: {DEFAULT_BITRATE}).",
    )
    parser.add_argument(
        "--device",
        help="PulseAudio/PipeWire source name (auto-detected if omitted).",
    )
    parser.add_argument(
        "-f", "--force",
        action="store_true",
        help="Overwrite existing output file without asking (CLI mode).",
    )
    parser.add_argument(
        "--list-devices",
        action="store_true",
        help="List available audio sources and exit.",
    )
    return parser


def confirm_cli_overwrite(output_path: Path, *, force: bool = False) -> bool:
    """Confirm overwriting an existing file in CLI mode unless --force is set."""
    if force or not output_path.exists():
        return True

    if not sys.stdin.isatty():
        raise ValidationError(
            f"Output file '{output_path}' already exists. Pass '--force' to overwrite."
        )

    try:
        answer = input(f"File '{output_path}' already exists. Overwrite? [y/N]: ")
    except EOFError:
        return False

    return answer.strip().lower() in {"y", "yes"}


def print_audio_sources() -> None:
    """Display available PulseAudio/PipeWire sources to stdout."""
    sources = list_audio_sources()
    if not sources:
        print("No audio sources were found.")
        return

    print("Available audio sources (sources ending with '.monitor' capture system audio):\n")
    for source in sources:
        tag = " [SYSTEM AUDIO]" if source.is_monitor else ""
        print(f"  - {source.name}{tag}")


def run_cli_recording(
    output_path: Path,
    device: str,
    bitrate: str,
    duration: int | None,
) -> int:
    """Run an interactive or timed recording session in the terminal."""
    print(f"Device  : {device}")
    print(f"Output  : {output_path}")
    print(f"Quality : MP3 ({bitrate})")
    if duration is not None:
        print(f"Duration: {duration} seconds")
    else:
        print("Recording... Press Ctrl+C to stop and save.")
    print("-" * 50)

    recorder = AudioRecorder()
    recorder.start(
        output_path=output_path,
        device=device,
        bitrate=bitrate,
        duration=duration,
        show_stats=True,
        capture_stderr=False,
    )

    stop_requested = False

    def _handle_signal(_sig, _frame) -> None:
        nonlocal stop_requested
        if stop_requested:
            return
        stop_requested = True
        print("\nFinalizing recording and saving MP3...")

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    try:
        while not stop_requested and recorder.poll() is None:
            time.sleep(0.1)
        result = recorder.stop() if stop_requested else recorder.wait()
    finally:
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)

    size_label = format_file_size(result.size_bytes)
    print(f"\nDone! Audio saved to: {result.output_path} ({size_label})")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Main CLI and GUI entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        check_system_dependencies(check_ffmpeg_support=not args.list_devices)

        if args.list_devices:
            print_audio_sources()
            return 0

        use_cli = args.cli or args.output is not None or args.duration is not None

        if not use_cli:
            from ignorecorder.gui import launch_gui
            launch_gui()
            return 0

        bitrate = validate_bitrate(args.bitrate)
        duration = validate_duration(args.duration)
        device = args.device or get_default_monitor()
        output_path = resolve_cli_output_path(args.output, create_dir=True)

        if not confirm_cli_overwrite(output_path, force=args.force):
            print("Recording canceled. Use '--force' to overwrite existing files.", file=sys.stderr)
            return 1

        return run_cli_recording(
            output_path=output_path,
            device=device,
            bitrate=bitrate,
            duration=duration,
        )
    except IgnoRecorderError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
