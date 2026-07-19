"""
calibrate.py
-------------
A standalone tuning tool. Run this BEFORE using the main app if snap
detection is misfiring on other sounds (claps, taps, keyboard, voice).

It prints live values for every loud block:
    ENERGY | THRESHOLD | HF_RATIO | RESULT

Do this:
  1. Run: python calibrate.py
  2. Snap a few times — note the typical HF_RATIO values (should print as
     "SNAP (confirmed)" ).
  3. Then clap, tap the desk, or talk — note what those values look like
     and whether they get rejected.
  4. If other sounds are still confirming as snaps, increase HF_RATIO_MIN
     and/or DECAY_RATIO below, then re-run.
  5. Once you're happy with the values, apply the same numbers to the
     `SnapDetector(...)` call in `gui.py` / `main.py`.

This script does NOT control music — it's just for tuning the ear.
"""

from snap_detector import SnapDetector

# ---- Try adjusting these if detection is inaccurate ----
SENSITIVITY = 3.2      # how many x the background level a spike must exceed
ONSET_RATIO = 3.0      # how much louder than the previous block (sudden-ness)
HF_RATIO_MIN = 0.42    # minimum high-frequency fraction (raise = stricter)
DECAY_RATIO = 0.55     # how fast it must decay after the spike (raise = stricter)
# ----------------------------------------------------------


def main():
    detector = SnapDetector(
        sensitivity=SENSITIVITY,
        onset_ratio=ONSET_RATIO,
        hf_threshold=HF_RATIO_MIN,
        decay_ratio=DECAY_RATIO,
        refractory_sec=0.15,  # shorter here so rapid test sounds aren't swallowed
    )

    snap_count = 0

    def on_level(energy, threshold, hf_ratio):
        # Only print blocks that were loud enough to be interesting —
        # otherwise this scrolls too fast to read.
        if energy > threshold * 0.6:
            marker = ""
            if hf_ratio > 0:
                marker = "  <- candidate spike"
            print(f"energy={energy:.5f}  threshold={threshold:.5f}  hf_ratio={hf_ratio:.3f}{marker}")

    def on_snap():
        nonlocal snap_count
        snap_count += 1
        print(f"*** SNAP (confirmed) — total so far: {snap_count} ***\n")

    detector.on_level(on_level)
    detector.on_snap(on_snap)

    print("Current settings:")
    print(f"  SENSITIVITY  = {SENSITIVITY}")
    print(f"  ONSET_RATIO  = {ONSET_RATIO}")
    print(f"  HF_RATIO_MIN = {HF_RATIO_MIN}")
    print(f"  DECAY_RATIO  = {DECAY_RATIO}")
    print()
    print("Try snapping, clapping, tapping the desk, and talking to compare.")
    print("Ctrl+C to stop.\n")

    detector.run()


if __name__ == "__main__":
    main()
