import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

import imageio_ffmpeg
import numpy as np
import sounddevice as sd


class AudioEngineError(Exception):
    pass


@dataclass
class DecodedAudio:
    samples: np.ndarray
    sample_rate: int
    channels: int


class DualOutputPlayer:
    def __init__(self, status_cb: Optional[Callable[[str], None]] = None):
        self._status_cb = status_cb or (lambda _msg: None)
        self._lock = threading.Lock()
        self._stream_a = None
        self._stream_b = None
        self._audio: Optional[DecodedAudio] = None
        self._playing = False
        self._start_time = 0.0
        self._device_a_last_frame = 0
        self._device_b_last_frame = 0
        self._ffmpeg_bin = None

    def _set_status(self, msg: str) -> None:
        self._status_cb(msg)

    def ensure_ffmpeg(self) -> str:
        if self._ffmpeg_bin is not None:
            return self._ffmpeg_bin

        system_ffmpeg = shutil.which("ffmpeg")
        if system_ffmpeg is not None:
            self._ffmpeg_bin = system_ffmpeg
            return self._ffmpeg_bin

        try:
            bundled_ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        except Exception as exc:
            raise AudioEngineError(
                "FFmpeg not found. Install FFmpeg in PATH or install imageio-ffmpeg."
            ) from exc

        if not bundled_ffmpeg:
            raise AudioEngineError(
                "FFmpeg not found. Install FFmpeg in PATH or install imageio-ffmpeg."
            )

        self._ffmpeg_bin = bundled_ffmpeg
        return self._ffmpeg_bin

    def decode_media(self, media_path: str, sample_rate: int = 48000, channels: int = 2) -> DecodedAudio:
        ffmpeg_bin = self.ensure_ffmpeg()

        cmd = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            media_path,
            "-f",
            "f32le",
            "-ac",
            str(channels),
            "-ar",
            str(sample_rate),
            "pipe:1",
        ]

        self._set_status("Decoding media with FFmpeg...")
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise AudioEngineError(f"FFmpeg decode failed: {err or 'unknown error'}")

        raw = proc.stdout
        if not raw:
            raise AudioEngineError("Decoded audio is empty.")

        samples = np.frombuffer(raw, dtype=np.float32)
        if samples.size % channels != 0:
            samples = samples[: samples.size - (samples.size % channels)]

        samples = samples.reshape((-1, channels))
        self._set_status(f"Decoded {len(samples)} frames at {sample_rate} Hz.")
        return DecodedAudio(samples=samples, sample_rate=sample_rate, channels=channels)

    def load(self, media_path: str) -> None:
        with self._lock:
            if self._playing:
                self.stop()
            self._audio = self.decode_media(media_path)

    def _make_callback(self, device_key: str):
        def callback(outdata, frames, _time_info, status):
            if status:
                self._set_status(f"Audio stream warning ({device_key}): {status}")

            with self._lock:
                if not self._playing or self._audio is None:
                    outdata.fill(0)
                    return

                elapsed = max(0.0, time.perf_counter() - self._start_time)
                target_frame = int(elapsed * self._audio.sample_rate)

                if device_key == "a":
                    target_frame = max(target_frame, self._device_a_last_frame)
                else:
                    target_frame = max(target_frame, self._device_b_last_frame)

                end_frame = target_frame + frames
                chunk = self._audio.samples[target_frame:end_frame]

                if len(chunk) < frames:
                    pad = np.zeros((frames - len(chunk), self._audio.channels), dtype=np.float32)
                    chunk = np.vstack([chunk, pad])
                    self._playing = False
                    self._set_status("Playback completed.")

                outdata[:] = chunk

                if device_key == "a":
                    self._device_a_last_frame = end_frame
                else:
                    self._device_b_last_frame = end_frame

        return callback

    def play(self, device_a: int, device_b: int) -> None:
        with self._lock:
            if self._audio is None:
                raise AudioEngineError("No media loaded.")
            if self._playing:
                return

            self._device_a_last_frame = 0
            self._device_b_last_frame = 0
            self._start_time = time.perf_counter()
            self._playing = True

            self._stream_a = sd.OutputStream(
                device=device_a,
                samplerate=self._audio.sample_rate,
                channels=self._audio.channels,
                dtype="float32",
                callback=self._make_callback("a"),
                blocksize=1024,
            )

            self._stream_b = sd.OutputStream(
                device=device_b,
                samplerate=self._audio.sample_rate,
                channels=self._audio.channels,
                dtype="float32",
                callback=self._make_callback("b"),
                blocksize=1024,
            )

            self._stream_a.start()
            self._stream_b.start()
            self._set_status("Playing on both devices.")

    def stop(self) -> None:
        with self._lock:
            self._playing = False

            if self._stream_a is not None:
                try:
                    self._stream_a.stop()
                    self._stream_a.close()
                finally:
                    self._stream_a = None

            if self._stream_b is not None:
                try:
                    self._stream_b.stop()
                    self._stream_b.close()
                finally:
                    self._stream_b = None

            self._set_status("Stopped.")

    def is_playing(self) -> bool:
        with self._lock:
            return self._playing


def list_output_devices():
    devices = sd.query_devices()
    hostapis = sd.query_hostapis()

    output_devices = []
    for idx, dev in enumerate(devices):
        if dev["max_output_channels"] <= 0:
            continue
        host_name = hostapis[dev["hostapi"]]["name"]
        label = f"[{idx}] {dev['name']} ({host_name})"
        output_devices.append((idx, label))

    return output_devices
