import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import vlc
except Exception:
    vlc = None

from audio_engine import AudioEngineError, DualOutputPlayer, list_output_devices


VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".wmv"}


class DualAudioApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Dual Bluetooth Audio Player")
        self.geometry("760x420")
        self.minsize(700, 380)

        self.player = DualOutputPlayer(self.set_status)
        self.media_path = ""
        self.devices = []
        self._vlc_instance = None
        self._video_player = None
        self._play_monitor_job = None

        self._build_ui()
        self.refresh_devices()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        root = ttk.Frame(self, padding=16)
        root.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(
            root,
            text="Play the same audio on two Bluetooth headphones",
            font=("Segoe UI", 14, "bold"),
        )
        title.pack(anchor="w", pady=(0, 14))

        file_frame = ttk.Frame(root)
        file_frame.pack(fill=tk.X, pady=6)

        ttk.Label(file_frame, text="Media File:").pack(side=tk.LEFT)
        self.file_var = tk.StringVar(value="No file selected")
        ttk.Label(file_frame, textvariable=self.file_var).pack(side=tk.LEFT, padx=8)
        ttk.Button(file_frame, text="Choose File", command=self.choose_file).pack(side=tk.RIGHT)

        dev_frame = ttk.LabelFrame(root, text="Output Devices", padding=12)
        dev_frame.pack(fill=tk.X, pady=12)

        ttk.Label(dev_frame, text="Device A:").grid(row=0, column=0, sticky="w", pady=6)
        ttk.Label(dev_frame, text="Device B:").grid(row=1, column=0, sticky="w", pady=6)

        self.dev_a_var = tk.StringVar()
        self.dev_b_var = tk.StringVar()

        self.dev_a_combo = ttk.Combobox(dev_frame, textvariable=self.dev_a_var, state="readonly", width=80)
        self.dev_b_combo = ttk.Combobox(dev_frame, textvariable=self.dev_b_var, state="readonly", width=80)

        self.dev_a_combo.grid(row=0, column=1, sticky="we", padx=8, pady=6)
        self.dev_b_combo.grid(row=1, column=1, sticky="we", padx=8, pady=6)

        dev_frame.columnconfigure(1, weight=1)

        controls = ttk.Frame(root)
        controls.pack(fill=tk.X, pady=10)

        ttk.Button(controls, text="Refresh Devices", command=self.refresh_devices).pack(side=tk.LEFT)
        ttk.Button(controls, text="Load", command=self.load_media).pack(side=tk.LEFT, padx=8)
        ttk.Button(controls, text="Play", command=self.play).pack(side=tk.LEFT)
        ttk.Button(controls, text="Stop", command=self.stop).pack(side=tk.LEFT, padx=8)

        tips = ttk.Label(
            root,
            text=(
                "Tip: For best sync, connect both Bluetooth devices before opening the app. "
                "Some device pairs may still have slight delay differences. "
                "For video files, playback opens in fullscreen video mode (muted video + dual headphone audio)."
            ),
            wraplength=700,
        )
        tips.pack(anchor="w", pady=(10, 12))

        self.status_var = tk.StringVar(value="Ready")
        status = ttk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN, anchor="w")
        status.pack(fill=tk.X, side=tk.BOTTOM)

    def set_status(self, msg: str):
        self.status_var.set(msg)
        self.update_idletasks()

    def choose_file(self):
        path = filedialog.askopenfilename(
            title="Select media file",
            filetypes=[
                ("Media files", "*.mp3 *.wav *.flac *.aac *.m4a *.mp4 *.mkv *.mov"),
                ("All files", "*.*"),
            ],
        )
        if path:
            self.media_path = path
            self.file_var.set(path)
            self.set_status("Media selected. Click Load.")

    def refresh_devices(self):
        try:
            self.devices = list_output_devices()
        except Exception as exc:
            messagebox.showerror("Device Error", f"Unable to query output devices: {exc}")
            return

        labels = [label for _idx, label in self.devices]
        self.dev_a_combo["values"] = labels
        self.dev_b_combo["values"] = labels

        if labels:
            self.dev_a_combo.current(0)
            self.dev_b_combo.current(0 if len(labels) == 1 else 1)
            self.set_status(f"Found {len(labels)} output devices.")
        else:
            self.set_status("No output devices found.")

    def _selected_device_indices(self):
        if not self.devices:
            raise AudioEngineError("No output devices available.")

        a_i = self.dev_a_combo.current()
        b_i = self.dev_b_combo.current()

        if a_i < 0 or b_i < 0:
            raise AudioEngineError("Please select both output devices.")

        dev_a = self.devices[a_i][0]
        dev_b = self.devices[b_i][0]

        if dev_a == dev_b:
            raise AudioEngineError("Please select two different output devices.")

        return dev_a, dev_b

    def load_media(self):
        if not self.media_path:
            messagebox.showwarning("No file", "Please choose a media file first.")
            return

        try:
            self.player.load(self.media_path)
            self.set_status("Media loaded. Click Play.")
        except AudioEngineError as exc:
            messagebox.showerror("Load Error", str(exc))
            self.set_status("Load failed.")
        except Exception as exc:
            messagebox.showerror("Load Error", f"Unexpected error: {exc}")
            self.set_status("Load failed.")

    def play(self):
        try:
            dev_a, dev_b = self._selected_device_indices()
            self.player.play(dev_a, dev_b)
            self._start_video_if_supported()
            self._start_playback_monitor()
        except AudioEngineError as exc:
            messagebox.showerror("Play Error", str(exc))
            self.set_status("Playback failed.")
        except Exception as exc:
            messagebox.showerror("Play Error", f"Unexpected error: {exc}")
            self.set_status("Playback failed.")

    def stop(self):
        try:
            self.player.stop()
            self._stop_video()
            self._stop_playback_monitor()
        except Exception as exc:
            messagebox.showerror("Stop Error", f"Unable to stop: {exc}")

    def _is_video_file(self) -> bool:
        if not self.media_path:
            return False
        dot = self.media_path.rfind(".")
        ext = self.media_path[dot:].lower() if dot >= 0 else ""
        return ext in VIDEO_EXTENSIONS

    def _start_video_if_supported(self):
        if not self._is_video_file():
            self._stop_video()
            return

        self._stop_video()

        if vlc is None:
            messagebox.showwarning(
                "Video Playback",
                "python-vlc is not installed. Audio will play, but fullscreen video is disabled.",
            )
            return

        try:
            self._vlc_instance = vlc.Instance("--no-audio")
            self._video_player = self._vlc_instance.media_player_new()
            media = self._vlc_instance.media_new(self.media_path)
            self._video_player.set_media(media)
            self._video_player.play()
            self.after(350, self._set_video_fullscreen)
            self.set_status("Playing on both devices. Video fullscreen started.")
        except Exception as exc:
            self._stop_video()
            messagebox.showwarning(
                "Video Playback",
                f"Could not start fullscreen video: {exc}. Audio will continue.",
            )

    def _set_video_fullscreen(self):
        if self._video_player is None:
            return
        try:
            self._video_player.set_fullscreen(True)
        except Exception:
            pass

    def _stop_video(self):
        if self._video_player is not None:
            try:
                self._video_player.stop()
                self._video_player.release()
            finally:
                self._video_player = None

        if self._vlc_instance is not None:
            try:
                self._vlc_instance.release()
            finally:
                self._vlc_instance = None

    def _start_playback_monitor(self):
        self._stop_playback_monitor()
        self._monitor_playback_state()

    def _monitor_playback_state(self):
        if self.player.is_playing():
            self._play_monitor_job = self.after(300, self._monitor_playback_state)
            return

        self._play_monitor_job = None
        self._stop_video()

    def _stop_playback_monitor(self):
        if self._play_monitor_job is not None:
            self.after_cancel(self._play_monitor_job)
            self._play_monitor_job = None

    def _on_close(self):
        try:
            self.stop()
        finally:
            self.destroy()


if __name__ == "__main__":
    app = DualAudioApp()
    app.mainloop()
