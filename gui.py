"""
gui.py
-------
Clean desktop UI for the snap-controlled music player, built with Tkinter
(included with Python — no extra install needed).

Shows:
  - A live audio level meter with the current detection threshold marked
  - Current status (Idle / Listening / Snap detected!)
  - A log of recent gestures and actions
  - Sliders to tune sensitivity live, without restarting

Run:
    python gui.py
"""

import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from datetime import datetime

from snap_detector import SnapDetector, GestureAggregator
from media_controller import MediaKeyController

# ---------- Colors / style ----------
BG = "#1e1f26"
PANEL = "#2a2c38"
ACCENT = "#7c5cff"
ACCENT_2 = "#3ddc97"
TEXT = "#f0f0f5"
SUBTEXT = "#9a9bb0"
METER_BG = "#12131a"
THRESHOLD_COLOR = "#ff5c7a"


class SnapMusicApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Snap Music Control")
        self.root.geometry("480x610")
        self.root.configure(bg=BG)
        self.root.resizable(False, False)

        self.music = MediaKeyController()
        self.detector = SnapDetector(sensitivity=3.2, onset_ratio=3.0, hf_threshold=0.42, decay_ratio=0.55, refractory_sec=0.25)
        self.aggregator = GestureAggregator(window_sec=0.6)

        self.detector.on_level(self._queue_level)
        self.detector.on_snap(self.aggregator.register_snap)
        self.aggregator.on_gesture(self._queue_gesture)

        self._level_queue = queue.Queue()
        self._event_queue = queue.Queue()
        self._track_queue = queue.Queue()
        self._stop_event = threading.Event()
        self._audio_thread = None
        self._current_level = 0.0
        self._current_threshold = 0.001

        self._build_ui()
        self._poll_queues()
        self._flush_loop()
        self._start_track_polling()

    # ---------- UI construction ----------
    def _build_ui(self):
        pad = 16

        header = tk.Label(
            self.root, text="🎵 Snap Music Control", font=("Segoe UI", 18, "bold"),
            bg=BG, fg=TEXT,
        )
        header.pack(pady=(pad, 4))

        self.status_label = tk.Label(
            self.root, text="Idle — press Start", font=("Segoe UI", 11),
            bg=BG, fg=SUBTEXT,
        )
        self.status_label.pack(pady=(0, 4))

        self.track_label = tk.Label(
            self.root, text="", font=("Segoe UI", 10, "italic"),
            bg=BG, fg=ACCENT_2, wraplength=440,
        )
        self.track_label.pack(pady=(0, pad))

        # ---- Level meter ----
        meter_frame = tk.Frame(self.root, bg=BG)
        meter_frame.pack(pady=(0, pad))
        tk.Label(meter_frame, text="Audio Level", font=("Segoe UI", 9), bg=BG, fg=SUBTEXT).pack(anchor="w")
        self.meter_canvas = tk.Canvas(meter_frame, width=440, height=36, bg=METER_BG, highlightthickness=0)
        self.meter_canvas.pack(pady=(4, 0))

        # ---- Controls ----
        controls = tk.Frame(self.root, bg=BG)
        controls.pack(pady=(0, pad))

        self.start_button = tk.Button(
            controls, text="▶  Start Listening", command=self._toggle_listening,
            bg=ACCENT, fg="white", font=("Segoe UI", 11, "bold"),
            activebackground="#6a4be0", relief="flat", padx=18, pady=8, cursor="hand2",
        )
        self.start_button.pack()

        # ---- Sensitivity slider ----
        slider_frame = tk.Frame(self.root, bg=BG)
        slider_frame.pack(pady=(0, pad), fill="x", padx=pad)

        tk.Label(slider_frame, text="Sensitivity (lower = more sensitive)",
                 font=("Segoe UI", 9), bg=BG, fg=SUBTEXT).pack(anchor="w")
        self.sensitivity_var = tk.DoubleVar(value=3.2)
        sensitivity_slider = ttk.Scale(
            slider_frame, from_=1.5, to=5.0, variable=self.sensitivity_var,
            command=self._on_sensitivity_change, orient="horizontal",
        )
        sensitivity_slider.pack(fill="x", pady=(4, 10))

        tk.Label(slider_frame, text="Strictness (higher = rejects claps/taps/voice better)",
                 font=("Segoe UI", 9), bg=BG, fg=SUBTEXT).pack(anchor="w")
        self.strictness_var = tk.DoubleVar(value=0.42)
        strictness_slider = ttk.Scale(
            slider_frame, from_=0.25, to=0.65, variable=self.strictness_var,
            command=self._on_strictness_change, orient="horizontal",
        )
        strictness_slider.pack(fill="x", pady=(4, 0))

        # ---- Gesture legend ----
        legend = tk.Frame(self.root, bg=PANEL)
        legend.pack(pady=(0, pad), fill="x", padx=pad)
        for text in ["1 snap → Play/Pause", "2 snaps → Next", "3 snaps → Previous"]:
            tk.Label(legend, text=text, font=("Segoe UI", 9), bg=PANEL, fg=TEXT, anchor="w").pack(
                fill="x", padx=10, pady=3
            )

        # ---- Log ----
        tk.Label(self.root, text="Activity Log", font=("Segoe UI", 9), bg=BG, fg=SUBTEXT).pack(anchor="w", padx=pad)
        log_frame = tk.Frame(self.root, bg=BG)
        log_frame.pack(fill="both", expand=True, padx=pad, pady=(4, pad))

        self.log_box = tk.Listbox(
            log_frame, bg=PANEL, fg=TEXT, font=("Consolas", 9),
            relief="flat", highlightthickness=0, selectbackground=ACCENT,
        )
        self.log_box.pack(fill="both", expand=True)

    # ---------- Actions ----------
    def _toggle_listening(self):
        if self._audio_thread is None or not self._audio_thread.is_alive():
            self._stop_event.clear()
            self._audio_thread = threading.Thread(target=self._run_detector, daemon=True)
            self._audio_thread.start()
            self.start_button.config(text="⏹  Stop Listening", bg=THRESHOLD_COLOR)
            self.status_label.config(text="Calibrating...", fg=ACCENT_2)
        else:
            self._stop_event.set()
            self.start_button.config(text="▶  Start Listening", bg=ACCENT)
            self.status_label.config(text="Idle", fg=SUBTEXT)

    def _run_detector(self):
        self._log("Started listening.")
        self.detector.run(stop_event=self._stop_event)
        self._log("Stopped listening.")

    def _on_sensitivity_change(self, value):
        self.detector.sensitivity = float(value)

    def _on_strictness_change(self, value):
        self.detector.hf_threshold = float(value)

    def _start_track_polling(self):
        def loop():
            while True:
                try:
                    name = self.music.current_track_name()
                except Exception:
                    name = "(track info unavailable)"
                self._track_queue.put(name)
                time.sleep(2)

        threading.Thread(target=loop, daemon=True).start()

    def _refresh_track_soon(self):
        """After a gesture, the player takes a moment to update — fetch again shortly after."""
        def delayed():
            time.sleep(0.7)
            try:
                name = self.music.current_track_name()
                self._track_queue.put(name)
            except Exception:
                pass

        threading.Thread(target=delayed, daemon=True).start()

    # ---------- Thread-safe queues -> UI ----------
    def _queue_level(self, energy, threshold, hf_ratio):
        self._level_queue.put((energy, threshold))

    def _queue_gesture(self, count):
        self._event_queue.put(count)

    def _poll_queues(self):
        # Drain level queue (keep only the latest for smooth meter updates)
        latest_level = None
        while not self._level_queue.empty():
            latest_level = self._level_queue.get_nowait()
        if latest_level:
            self._current_level, self._current_threshold = latest_level
            self._draw_meter()
            self.status_label.config(text="Listening...", fg=ACCENT_2)

        # Drain gesture queue
        while not self._event_queue.empty():
            count = self._event_queue.get_nowait()
            self._handle_gesture(count)

        # Drain track name queue (keep latest)
        latest_track = None
        while not self._track_queue.empty():
            latest_track = self._track_queue.get_nowait()
        if latest_track is not None:
            self.track_label.config(text=f"🎧 {latest_track}")

        self.root.after(40, self._poll_queues)

    def _flush_loop(self):
        self.aggregator.flush()
        self.root.after(100, self._flush_loop)

    def _handle_gesture(self, count):
        action_map = {1: "Play/Pause", 2: "Next track", 3: "Previous track"}
        action = action_map.get(count, f"{count} snaps (no action)")
        self.status_label.config(text=f"Snap detected! → {action}", fg=ACCENT)

        if count == 1:
            self.music.play_pause()
        elif count == 2:
            self.music.next_track()
        elif count == 3:
            self.music.previous_track()

        self._log(f"{count} snap(s) → {action}")
        self._refresh_track_soon()

    def _log(self, message: str):
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.log_box.insert(0, f"[{timestamp}] {message}")

    # ---------- Meter drawing ----------
    def _draw_meter(self):
        self.meter_canvas.delete("all")
        w, h = 440, 36

        # Normalize level for display (log-ish scaling feels better for audio)
        display_level = min(self._current_level * 40, 1.0)
        display_threshold = min(self._current_threshold * 40, 1.0)

        bar_width = int(display_level * w)
        color = THRESHOLD_COLOR if self._current_level > self._current_threshold else ACCENT

        self.meter_canvas.create_rectangle(0, 0, w, h, fill=METER_BG, outline="")
        self.meter_canvas.create_rectangle(0, 0, bar_width, h, fill=color, outline="")

        threshold_x = int(display_threshold * w)
        self.meter_canvas.create_line(threshold_x, 0, threshold_x, h, fill=THRESHOLD_COLOR, width=2)

    def on_close(self):
        self._stop_event.set()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = SnapMusicApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
