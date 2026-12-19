"""Native GTK 3 desktop interface for IgnoRecorder."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from pathlib import Path

from ignorecorder.audio import get_default_monitor, list_audio_sources
from ignorecorder.config import (
    APP_TITLE,
    DEFAULT_BITRATE,
    DEFAULT_FILENAME_PREFIX,
    SUPPORTED_BITRATES,
    RecorderSettings,
    load_settings,
    save_settings,
)
from ignorecorder.errors import (
    AudioBackendError,
    DependencyError,
    IgnoRecorderError,
    RecordingError,
    ValidationError,
)
from ignorecorder.files import (
    format_file_size,
    generate_default_filename,
    resolve_output_path,
)
from ignorecorder.recorder import AudioRecorder, RecordingResult


def launch_gui() -> None:
    """Import GTK 3 on demand and launch the native desktop application."""
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise DependencyError(
            "No graphical display (DISPLAY or WAYLAND_DISPLAY) detected. "
            "Run with '--cli' to record from the terminal."
        )

    try:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import GLib, Gtk, Pango
    except (ImportError, ValueError) as exc:
        raise DependencyError(
            "GTK 3 / PyGObject is not available. "
            "On Debian/Ubuntu install it with: sudo apt install python3-gi gir1.2-gtk-3.0 "
            "or run with '--cli' for terminal mode."
        ) from exc

    class IgnoRecorderWindow(Gtk.Window):
        def __init__(self) -> None:
            GLib.set_prgname("ignorecorder")
            GLib.set_application_name("IgnoRecorder")
            super().__init__(title=APP_TITLE)
            self.set_border_width(16)
            self.set_default_size(520, 340)
            self.set_position(Gtk.WindowPosition.CENTER)
            self.set_resizable(False)

            icon_path = Path(__file__).resolve().parent / "assets" / "icon.png"
            if icon_path.is_file():
                try:
                    self.set_icon_from_file(str(icon_path))
                except GLib.Error:
                    pass

            self.recorder = AudioRecorder()
            self.timer_id: int | None = None
            self.is_stopping = False
            self.close_after_stop = False
            self.settings = load_settings()

            self.connect("delete-event", self.on_close_window)

            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            self.add(vbox)

            # Timer and status panel
            frame_timer = Gtk.Frame()
            frame_timer.set_shadow_type(Gtk.ShadowType.IN)
            box_timer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            box_timer.set_margin_top(14)
            box_timer.set_margin_bottom(14)
            box_timer.set_margin_start(12)
            box_timer.set_margin_end(12)

            self.lbl_timer = Gtk.Label(label="00:00:00")
            timer_attrs = Pango.AttrList()
            timer_attrs.insert(Pango.attr_scale_new(2.6))
            timer_attrs.insert(Pango.attr_weight_new(Pango.Weight.BOLD))
            self.lbl_timer.set_attributes(timer_attrs)
            box_timer.pack_start(self.lbl_timer, False, False, 0)

            self.lbl_status = Gtk.Label(label="Ready to record")
            self.lbl_status.set_line_wrap(True)
            self.lbl_status.set_justify(Gtk.Justification.CENTER)
            box_timer.pack_start(self.lbl_status, False, False, 0)

            frame_timer.add(box_timer)
            vbox.pack_start(frame_timer, False, False, 0)

            # Settings form
            grid = Gtk.Grid(column_spacing=10, row_spacing=10)
            vbox.pack_start(grid, False, False, 0)

            # 1. Audio source
            lbl_device = Gtk.Label(label="Audio source:", xalign=0)
            self.combo_device = Gtk.ComboBoxText()
            self.combo_device.set_hexpand(True)

            self.btn_refresh_devices = Gtk.Button(label="↻")
            self.btn_refresh_devices.set_tooltip_text("Refresh audio devices")
            self.btn_refresh_devices.connect("clicked", lambda *_: self.load_devices())

            box_device = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            box_device.pack_start(self.combo_device, True, True, 0)
            box_device.pack_start(self.btn_refresh_devices, False, False, 0)

            grid.attach(lbl_device, 0, 0, 1, 1)
            grid.attach(box_device, 1, 0, 1, 1)

            # 2. MP3 quality
            lbl_bitrate = Gtk.Label(label="MP3 bitrate:", xalign=0)
            self.combo_bitrate = Gtk.ComboBoxText()
            active_bitrate_idx = 1
            for idx, br in enumerate(SUPPORTED_BITRATES):
                self.combo_bitrate.append_text(br)
                if br == self.settings.bitrate:
                    active_bitrate_idx = idx
            self.combo_bitrate.set_active(active_bitrate_idx)

            grid.attach(lbl_bitrate, 0, 1, 1, 1)
            grid.attach(self.combo_bitrate, 1, 1, 1, 1)

            # 3. Output directory
            lbl_dir = Gtk.Label(label="Output folder:", xalign=0)
            self.entry_dir = Gtk.Entry()
            self.entry_dir.set_hexpand(True)
            self.entry_dir.set_text(self.settings.output_dir)

            self.btn_browse_dir = Gtk.Button(label="Browse...")
            self.btn_browse_dir.set_tooltip_text("Choose destination folder")
            self.btn_browse_dir.connect("clicked", self.on_browse_folder)

            box_dir = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            box_dir.pack_start(self.entry_dir, True, True, 0)
            box_dir.pack_start(self.btn_browse_dir, False, False, 0)

            grid.attach(lbl_dir, 0, 2, 1, 1)
            grid.attach(box_dir, 1, 2, 1, 1)

            # 4. File name
            lbl_filename = Gtk.Label(label="File name:", xalign=0)
            self.entry_filename = Gtk.Entry()
            self.entry_filename.set_hexpand(True)
            self.entry_filename.set_text(generate_default_filename())

            self.btn_new_filename = Gtk.Button(label="↻")
            self.btn_new_filename.set_tooltip_text("Generate new timestamped filename")
            self.btn_new_filename.connect(
                "clicked",
                lambda *_: self.entry_filename.set_text(generate_default_filename()),
            )

            box_filename = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            box_filename.pack_start(self.entry_filename, True, True, 0)
            box_filename.pack_start(self.btn_new_filename, False, False, 0)

            grid.attach(lbl_filename, 0, 3, 1, 1)
            grid.attach(box_filename, 1, 3, 1, 1)

            # Action buttons
            box_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            box_actions.set_margin_top(6)

            self.btn_record = Gtk.Button(label="●  Start Recording")
            self.btn_record.get_style_context().add_class("suggested-action")
            self.btn_record.set_size_request(-1, 44)
            self.btn_record.connect("clicked", self.on_toggle_recording)
            box_actions.pack_start(self.btn_record, True, True, 0)

            self.btn_open_folder = Gtk.Button(label="Open Folder")
            self.btn_open_folder.connect("clicked", self.on_open_folder)
            box_actions.pack_start(self.btn_open_folder, False, False, 0)

            vbox.pack_start(box_actions, False, False, 0)

            # Footer status
            self.lbl_footer = Gtk.Label(label="", xalign=0)
            self.lbl_footer.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            vbox.pack_start(self.lbl_footer, False, False, 0)

            self._form_widgets = (
                self.combo_device,
                self.btn_refresh_devices,
                self.combo_bitrate,
                self.entry_dir,
                self.btn_browse_dir,
                self.entry_filename,
                self.btn_new_filename,
            )

            self.load_devices()

        def _set_status(self, message: str, color: str | None = None, bold: bool = False) -> None:
            if color is None and not bold:
                self.lbl_status.set_text(message)
                return
            escaped = GLib.markup_escape_text(message)
            attrs = []
            if color:
                attrs.append(f"foreground='{color}'")
            if bold:
                attrs.append("weight='bold'")
            attr_str = " ".join(attrs)
            self.lbl_status.set_markup(f"<span {attr_str}>{escaped}</span>")

        def _set_controls_enabled(self, enabled: bool) -> None:
            for widget in self._form_widgets:
                widget.set_sensitive(enabled)

        def load_devices(self) -> None:
            self.combo_device.remove_all()
            try:
                sources = list_audio_sources()
            except IgnoRecorderError as exc:
                self._set_status(str(exc), color="#e01b24", bold=True)
                self.lbl_footer.set_text("Check that PulseAudio or PipeWire is running.")
                return

            default_monitor = ""
            try:
                default_monitor = get_default_monitor()
            except AudioBackendError:
                pass

            active_index = 0
            for idx, source in enumerate(sources):
                self.combo_device.append(source.name, source.display_label)
                if source.name == default_monitor:
                    active_index = idx

            if sources:
                self.combo_device.set_active(active_index)
                if not self.recorder.has_active_session:
                    self._set_status("Ready to record")
            elif default_monitor:
                self.combo_device.append(default_monitor, default_monitor)
                self.combo_device.set_active(0)
            else:
                self._set_status("No audio sources detected.", color="#e01b24", bold=True)

        def on_browse_folder(self, _widget) -> None:
            dialog = Gtk.FileChooserDialog(
                title="Select Output Folder",
                parent=self,
                action=Gtk.FileChooserAction.SELECT_FOLDER,
            )
            dialog.add_buttons(
                "_Cancel", Gtk.ResponseType.CANCEL,
                "_Select", Gtk.ResponseType.OK,
            )

            current_dir = Path(self.entry_dir.get_text().strip() or str(Path.cwd())).expanduser()
            if current_dir.exists() and current_dir.is_dir():
                dialog.set_current_folder(str(current_dir))

            if dialog.run() == Gtk.ResponseType.OK:
                selected = dialog.get_filename()
                if selected:
                    self.entry_dir.set_text(selected)

            dialog.destroy()

        def on_open_folder(self, _widget) -> None:
            if not shutil.which("xdg-open"):
                self._set_status(
                    "Could not open folder: 'xdg-open' is not installed.",
                    color="#e01b24",
                    bold=True,
                )
                return

            folder = Path(self.entry_dir.get_text().strip() or str(Path.cwd())).expanduser()
            if not folder.exists() or not folder.is_dir():
                folder = Path.cwd()

            try:
                subprocess.Popen(["xdg-open", str(folder.resolve())])
            except OSError as exc:
                self._set_status(f"Could not open folder: {exc}", color="#e01b24", bold=True)

        def _confirm_overwrite(self, target_path: Path) -> bool:
            dialog = Gtk.MessageDialog(
                transient_for=self,
                flags=0,
                message_type=Gtk.MessageType.QUESTION,
                buttons=Gtk.ButtonsType.YES_NO,
                text="Overwrite existing file?",
            )
            dialog.format_secondary_text(
                f"The file '{target_path.name}' already exists in '{target_path.parent}'.\n"
                "Do you want to replace it?"
            )
            response = dialog.run()
            dialog.destroy()
            return response == Gtk.ResponseType.YES

        def on_toggle_recording(self, _widget) -> None:
            if self.is_stopping:
                return
            if not self.recorder.has_active_session:
                self.start_recording()
            else:
                self.stop_recording()

        def start_recording(self) -> None:
            device = self.combo_device.get_active_id()
            if not device:
                self._set_status("Error: No audio source selected.", color="#e01b24", bold=True)
                return

            raw_dir = self.entry_dir.get_text().strip()
            raw_filename = self.entry_filename.get_text().strip()
            bitrate = self.combo_bitrate.get_active_text() or DEFAULT_BITRATE

            try:
                output_path = resolve_output_path(
                    directory=raw_dir,
                    filename=raw_filename,
                    create_dir=True,
                    avoid_auto_collision=True,
                )
            except ValidationError as exc:
                self._set_status(str(exc), color="#e01b24", bold=True)
                return

            # Ask before overwriting a custom filename that already exists
            is_auto_name = output_path.name.startswith(DEFAULT_FILENAME_PREFIX)
            if output_path.exists() and not is_auto_name:
                if not self._confirm_overwrite(output_path):
                    self._set_status("Recording canceled. Choose another filename.")
                    return

            self.entry_dir.set_text(str(output_path.parent))
            self.entry_filename.set_text(output_path.name)

            save_settings(RecorderSettings(output_dir=str(output_path.parent), bitrate=bitrate))

            try:
                self.recorder.start(
                    output_path=output_path,
                    device=device,
                    bitrate=bitrate,
                    show_stats=False,
                    capture_stderr=True,
                )
            except IgnoRecorderError as exc:
                self._set_status(str(exc), color="#e01b24", bold=True)
                return

            self.lbl_timer.set_text("00:00:00")
            self._set_status("● Recording system audio...", color="#e01b24", bold=True)
            self.lbl_footer.set_text(f"Recording to: {output_path.name}")

            self.btn_record.set_label("■  Stop & Save")
            ctx = self.btn_record.get_style_context()
            ctx.remove_class("suggested-action")
            ctx.add_class("destructive-action")

            self._set_controls_enabled(False)
            self.timer_id = GLib.timeout_add(250, self.on_tick_timer)

        def on_tick_timer(self) -> bool:
            if not self.recorder.has_active_session or self.is_stopping:
                return False

            if self.recorder.poll() is not None:
                self.stop_recording()
                return False

            elapsed = int(self.recorder.elapsed_seconds)
            hours, remainder = divmod(elapsed, 3600)
            minutes, seconds = divmod(remainder, 60)
            self.lbl_timer.set_text(f"{hours:02d}:{minutes:02d}:{seconds:02d}")
            return True

        def stop_recording(self) -> None:
            if self.is_stopping or not self.recorder.has_active_session:
                return

            self.is_stopping = True
            if self.timer_id is not None:
                GLib.source_remove(self.timer_id)
                self.timer_id = None

            self.btn_record.set_sensitive(False)
            self._set_status("Finalizing and saving MP3...")

            def _worker() -> None:
                result: RecordingResult | None = None
                error: str | None = None
                try:
                    result = self.recorder.stop()
                except IgnoRecorderError as exc:
                    error = str(exc)
                GLib.idle_add(self._on_recording_finished, result, error)

            threading.Thread(target=_worker, daemon=True).start()

        def _on_recording_finished(
            self,
            result: RecordingResult | None,
            error: str | None,
        ) -> bool:
            self.is_stopping = False
            if self.close_after_stop:
                self.destroy()
                Gtk.main_quit()
                return False

            self.btn_record.set_sensitive(True)
            self.btn_record.set_label("●  Start Recording")

            ctx = self.btn_record.get_style_context()
            ctx.remove_class("destructive-action")
            ctx.add_class("suggested-action")

            self._set_controls_enabled(True)

            if error is not None or result is None:
                self._set_status(error or "Failed to save MP3 file.", color="#e01b24", bold=True)
                self.lbl_footer.set_text("Recording did not complete.")
            else:
                size_label = format_file_size(result.size_bytes)
                self._set_status("✔ Recording saved successfully!", color="#2ec27e", bold=True)
                self.lbl_footer.set_text(f"Saved: {result.output_path} ({size_label})")
            return False

        def on_close_window(self, *_args) -> bool:
            if self.recorder.has_active_session or self.is_stopping:
                self.close_after_stop = True
                self._set_status("Finalizing and saving MP3 before closing...")
                if not self.is_stopping:
                    self.stop_recording()
                # Keep the window alive until the background stop worker completes.
                return True

            if self.timer_id is not None:
                GLib.source_remove(self.timer_id)
                self.timer_id = None
            Gtk.main_quit()
            return False

    window = IgnoRecorderWindow()
    window.show_all()
    Gtk.main()
