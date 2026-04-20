# Dual Bluetooth Audio Desktop App (MVP)

This project is a desktop app that plays one media file to **two output audio devices at the same time** (for example, two different Bluetooth headphones/earbuds).

## Important Notes

- This MVP focuses on synchronized **audio playback** to two devices.
- On Windows, Bluetooth devices may add different latency, so perfect lip-sync for movies is difficult without advanced calibration.
- This app depends on FFmpeg to decode audio from common media formats (mp3, mp4, mkv, wav, flac, etc.).
- If FFmpeg is not installed system-wide, the app can use a bundled binary from `imageio-ffmpeg`.

## Features

- Select a media file
- Select two output devices
- Play the same audio stream on both devices
- For video files, open fullscreen video playback while audio plays on both selected devices
- Stop playback anytime
- Refresh device list

## Tech Stack

- Python 3.10+
- Tkinter (desktop UI)
- PortAudio via `sounddevice`
- NumPy
- FFmpeg (external binary)
- VLC + python-vlc (for fullscreen video window)

## Setup

1. Install Python 3.10 or newer.
2. Install Python dependencies:

```powershell
pip install -r requirements.txt
```

3. Optional: install FFmpeg globally and add it to PATH (recommended for advanced use). The app still works without this by using `imageio-ffmpeg`.
4. Install VLC Media Player (desktop app). `python-vlc` requires VLC runtime libraries.

## Run

```powershell
python app.py
```

## How It Works

1. The app uses FFmpeg to decode the selected media file into stereo PCM float audio.
2. Audio is buffered in memory.
3. Two output streams are opened (one per selected device).
4. Both streams read from a shared timeline clock to keep playback approximately synchronized.
5. If the selected file is a video format, VLC opens it in fullscreen with video-only output (muted), while dual-output audio continues through the selected headphones.

## Current Limitations

- Long media files can use high RAM because full audio is buffered.
- Bluetooth latency mismatch can still cause slight phase/echo effects depending on device pair.
- Fullscreen video depends on a working local VLC installation.

## Next Improvements

- Add per-device delay calibration slider
- Stream decoding in chunks (low memory)
- Add manual fullscreen toggle and ESC shortcut handling in-app
- Persist last selected devices
