# 🎵 Snap-Controlled Music Playback (Windows)

Control music playback with finger snaps, detected in real time from your
microphone — works with Spotify (Free or Premium), Apple Music, YouTube
Music, VLC, or anything else, because it simulates the same media keys as
your keyboard rather than calling any single app's API.

Includes a clean desktop GUI with a live audio meter for easy tuning.

## How it works
1. **Adaptive background tracking**: instead of a one-time calibration,
   the detector continuously tracks a rolling background noise level
   (median of the last ~0.5s of audio), so it stays accurate even while
   music is playing and volume changes.
2. **Onset detection**: a snap is a *sudden spike* compared to the previous
   instant — not just "loud." This is what separates a snap from music
   simply being loud.
3. **Spectral shape check**: snaps are broadband/high-frequency; this
   filters out bass-heavy music and voice.
3b. **Decay-shape confirmation**: a snap dies almost instantly (~20-40ms).
   The block immediately after a candidate spike is checked — if the sound
   hasn't dropped off fast, it's rejected (this is what filters out claps,
   desk taps, and speech, which sustain a bit longer than a snap).
4. **Gesture aggregation**: snaps within 0.6s are grouped into one gesture
   (1, 2, or 3 snaps) before an action fires.
5. **Playback control**: gestures trigger simulated Windows media key
   presses via the Win32 API — the OS routes them to whatever app currently
   owns the media session (Spotify, etc.).
6. **Track name display**: reads the current title/artist from Windows'
   `GlobalSystemMediaTransportControlsSessionManager` API (via the
   `winsdk` package) — the same system-level API that powers the Now
   Playing widget in the Windows volume flyout. Updates automatically
   every 2 seconds and right after each gesture.

## Gestures
| Gesture   | Action        |
|-----------|---------------|
| 1 snap    | Play / Pause  |
| 2 snaps   | Next track    |
| 3 snaps   | Previous track|

## Setup
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

**Optional — track name display:**
```
pip install -r requirements-optional.txt
```
This installs `winsdk`, which reads Windows' media session for the current
track name. It's optional: if it's not installed (or fails to install —
some Python versions don't have a prebuilt wheel for it yet), the app runs
fine without it and just shows a placeholder instead of the track name.

## Running

**GUI version (recommended):**
```
python gui.py
```
Opens a window with:
- A live audio level meter (the red line marks the current detection
  threshold — snaps need to cross it)
- The current track name/artist, live from Windows' media session API
- A Start/Stop button
- A sensitivity slider you can drag *while it's running* to tune live
- An activity log of every gesture detected

**CLI version:**
```
python main.py
```
Same detection logic, terminal output only.

## If snap detection is inaccurate: calibrate first

Before tuning blind, run the calibration tool:
```
python calibrate.py
```
It prints live numbers for every loud sound: energy, threshold, and
high-frequency ratio, plus whether it confirmed as a snap. Try:
1. Snapping a few times — note the `hf_ratio` values that get confirmed.
2. Clapping, tapping the desk, and talking — see if those get rejected.
3. If other sounds still confirm as snaps, raise `HF_RATIO_MIN` and/or
   `DECAY_RATIO` at the top of `calibrate.py`, save, and re-run.
4. Once it reliably tells snaps apart from other sounds, use those same
   numbers as the sensitivity/strictness slider positions in `gui.py`
   (or edit the `SnapDetector(...)` defaults in `main.py`/`gui.py` directly).

## Tuning tips (GUI)
- **Sensitivity** slider: how loud a sound must be relative to background
  to even be considered. Lower = catches quieter snaps but more false
  triggers.
- **Strictness** slider: how "snap-shaped" (spectrally) a sound must be.
  Raise this first if claps/taps/voice are triggering it.
- Watch the meter while music plays. If the bar is constantly near/over
  the threshold line even without snapping, increase sensitivity.

## Troubleshooting
- **No sound device found**: make sure your microphone is set as the
  default recording device in Windows Sound settings.
- **Snaps not detected / too sensitive**: use the sensitivity slider in
  the GUI, or adjust `sensitivity` in `main.py` for the CLI version
  (lower = more sensitive) — try values between 1.5 and 4.0.
- **Media keys not affecting Spotify**: make sure Spotify is the active/most
  recently used media app; Windows sends media keys to whichever app last
  claimed the media session.
- **Track name shows "(nothing playing)"**: the app needs to have started
  playback at least once — Windows only registers a media session once
  something has actually played. Try pressing play manually once first.
- **`winsdk` fails to build/install**: it may not yet publish a prebuilt
  wheel for very new Python versions, which forces pip to compile from
  source (requiring Visual Studio's C++ build tools). Easiest fix: skip it
  — the app works without it, just without track names. If you want it,
  either install "Desktop development with C++" via the Visual Studio
  Build Tools installer, or use a slightly older Python version (3.11/3.12)
  where `winsdk` has prebuilt wheels.

## Project structure
```
snap_detector.py     # Adaptive audio detection (signal processing core)
media_controller.py  # Win32 API + WinRT wrapper (media keys, track name)
gui.py                # Tkinter desktop UI with live meter
main.py               # CLI entry point (same detection logic, no UI)
calibrate.py           # Standalone tool for tuning detection thresholds
```

## Possible Extensions
- Replace the heuristic detector with a small trained audio classifier
  (CNN on mel-spectrograms) for even more robustness
- Add a system tray icon so it runs in the background
- Add more gestures (e.g., double-clap = mute)

---
*Portfolio project demonstrating real-time adaptive audio signal processing,
a Tkinter desktop UI, and OS-level system automation.*
