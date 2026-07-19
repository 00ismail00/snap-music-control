"""
main.py
--------
Command-line version of snap-controlled music playback (no GUI).
For the graphical version with a live meter, run gui.py instead.

Gestures:
    1 snap  -> Play / Pause
    2 snaps -> Next track
    3 snaps -> Previous track
"""

import threading
import time

from snap_detector import SnapDetector, GestureAggregator
from media_controller import MediaKeyController


def main():
    music = MediaKeyController()
    aggregator = GestureAggregator(window_sec=0.6)
    detector = SnapDetector(sensitivity=3.2, onset_ratio=3.0, hf_threshold=0.42, decay_ratio=0.55, refractory_sec=0.25)

    def handle_gesture(snap_count: int):
        if snap_count == 1:
            music.play_pause()
        elif snap_count == 2:
            music.next_track()
        elif snap_count == 3:
            music.previous_track()
        else:
            print(f"Detected {snap_count} snaps — no action mapped.")
            return
        time.sleep(0.7)  # give the player a moment to update
        print(f"   Now playing: {music.current_track_name()}")

    aggregator.on_gesture(handle_gesture)
    detector.on_snap(aggregator.register_snap)

    def flush_loop():
        while True:
            aggregator.flush()
            time.sleep(0.1)

    threading.Thread(target=flush_loop, daemon=True).start()

    print("🎵 Snap-controlled Media Playback (Windows) — CLI mode")
    print("   1 snap  = play/pause")
    print("   2 snaps = next track")
    print("   3 snaps = previous track\n")

    detector.run()


if __name__ == "__main__":
    main()
