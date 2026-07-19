"""
snap_detector.py
-----------------
Real-time finger-snap detection from microphone audio, with an ADAPTIVE
background level so detection stays accurate even while music is playing
(not just in a quiet room).

Why the original fixed-threshold approach struggled:
  It calibrated once, before you started, then used that single number
  forever. Once music starts playing, ambient volume changes constantly,
  so a fixed threshold either misses snaps (too high) or false-triggers on
  loud music (too low).

The fix — two signals combined:
  1. Adaptive background level: a rolling average of recent block energies
     (a short "memory" of ~0.5s), continuously updated, EXCLUDING blocks
     that were themselves flagged as snaps (so a snap doesn't immediately
     raise its own threshold).
  2. Onset detection: a snap isn't just "loud" — it's a SUDDEN spike
     compared to the immediately preceding block. Sustained loud music
     doesn't spike block-to-block the way a snap's sharp attack does.
  3. Spectral shape: snaps are broadband/high-frequency; bass-heavy music
     and voice are not, which further filters false positives.
"""

import numpy as np
import sounddevice as sd
import time
from collections import deque


class SnapDetector:
    def __init__(
        self,
        samplerate: int = 44100,
        blocksize: int = 1024,
        sensitivity: float = 3.2,
        onset_ratio: float = 3.0,
        hf_threshold: float = 0.42,
        decay_ratio: float = 0.55,
        refractory_sec: float = 0.25,
        background_window: int = 20,
    ):
        """
        Args:
            samplerate: audio sample rate in Hz.
            blocksize: samples per audio block (~23ms at 44100Hz).
            sensitivity: how far above the adaptive background a block's
                energy must be to be considered a candidate snap.
            onset_ratio: how much louder than the *immediately previous*
                block the current block must be (the "sudden spike" test).
            hf_threshold: minimum fraction of energy above 2kHz required —
                raise this to reject "dull" sounds like claps/taps/voice.
            decay_ratio: the block AFTER a candidate spike must drop to
                below this fraction of the spike's peak energy. Snaps decay
                almost instantly; claps/taps/speech sustain longer. This is
                the strongest filter against false positives — raise it
                (closer to 1.0) to be stricter, lower it to be more lenient.
            refractory_sec: minimum time between two counted snaps.
            background_window: number of recent blocks used to compute the
                rolling background level (~0.5s at defaults).
        """
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.sensitivity = sensitivity
        self.onset_ratio = onset_ratio
        self.hf_threshold = hf_threshold
        self.decay_ratio = decay_ratio
        self.refractory_sec = refractory_sec

        self._background = deque(maxlen=background_window)
        self._prev_energy = 0.0
        self._last_trigger_time = 0.0
        self._pending = None  # holds candidate spike awaiting decay confirmation

        self._on_snap_callback = None
        self._on_level_callback = None  # for UI meters

    @staticmethod
    def _rms(block: np.ndarray) -> float:
        return float(np.sqrt(np.mean(block.astype(np.float64) ** 2)))

    @staticmethod
    def _high_freq_ratio(block: np.ndarray, samplerate: int) -> float:
        spectrum = np.abs(np.fft.rfft(block))
        freqs = np.fft.rfftfreq(len(block), d=1.0 / samplerate)
        total_energy = np.sum(spectrum) + 1e-9
        high_energy = np.sum(spectrum[freqs > 2000])
        return high_energy / total_energy

    def _background_level(self) -> float:
        if not self._background:
            return 0.001
        return max(float(np.median(self._background)), 0.0005)

    def _evaluate(self, block: np.ndarray):
        """
        Two-stage detection:
          Stage 1 (this block): is it a sudden, loud, high-frequency spike?
              -> mark as a PENDING candidate, don't fire yet.
          Stage 2 (the very next block): did it decay almost immediately?
              -> if yes, CONFIRM as a snap. If no (sound sustained), reject.

        Returns (is_snap, energy, threshold, hf_ratio) for UI/debug purposes.
        """
        energy = self._rms(block)
        bg = self._background_level()
        threshold = bg * self.sensitivity

        is_snap = False
        hf_ratio = 0.0

        if self._pending is not None:
            # We're one block after a candidate spike — check decay shape.
            decayed = energy < self._pending["peak_energy"] * self.decay_ratio
            if decayed:
                is_snap = True
                hf_ratio = self._pending["hf_ratio"]
            self._pending = None
            # This block (post-spike) is noisy either way; don't pollute background.
        else:
            is_candidate = (
                energy > threshold
                and energy > self._prev_energy * self.onset_ratio
            )
            if is_candidate:
                hf_ratio = self._high_freq_ratio(block, self.samplerate)
                if hf_ratio > self.hf_threshold:
                    # Promising spike — wait one block to confirm it decays fast.
                    self._pending = {"peak_energy": energy, "hf_ratio": hf_ratio}
                else:
                    # Loud but spectrally "dull" (e.g. bass thump) — not a snap,
                    # safe to fold into background.
                    self._background.append(energy)
            else:
                self._background.append(energy)

        self._prev_energy = energy
        return is_snap, energy, threshold, hf_ratio

    def on_snap(self, callback):
        """callback() called each time a snap is detected."""
        self._on_snap_callback = callback

    def on_level(self, callback):
        """callback(energy, threshold, hf_ratio) called on every audio block —
        useful for driving a live UI meter or debug/calibration output."""
        self._on_level_callback = callback

    def run(self, stop_event=None):
        """
        Start listening. Blocks until interrupted (Ctrl+C) or until
        stop_event (a threading.Event) is set — used by the GUI to stop
        cleanly.
        """
        print("Listening for snaps... (background level adapts automatically)")

        def _cb(indata, frames, time_info, status):
            block = indata[:, 0]
            now = time.time()
            is_snap, energy, threshold, hf_ratio = self._evaluate(block)

            if self._on_level_callback:
                self._on_level_callback(energy, threshold, hf_ratio)

            if is_snap and (now - self._last_trigger_time) > self.refractory_sec:
                self._last_trigger_time = now
                if self._on_snap_callback:
                    self._on_snap_callback()

        with sd.InputStream(
            samplerate=self.samplerate,
            blocksize=self.blocksize,
            channels=1,
            callback=_cb,
        ):
            while True:
                if stop_event is not None and stop_event.is_set():
                    break
                time.sleep(0.05)


class GestureAggregator:
    """
    Groups rapid successive snaps into gestures:
      - 1 snap  -> play/pause
      - 2 snaps -> next track
      - 3 snaps -> previous track
    A gesture "closes" after `window_sec` of silence, then fires once.
    """

    def __init__(self, window_sec: float = 0.6):
        self.window_sec = window_sec
        self._timestamps = deque()
        self._on_gesture_callback = None

    def on_gesture(self, callback):
        """callback receives an int: number of snaps in the gesture."""
        self._on_gesture_callback = callback

    def register_snap(self):
        now = time.time()
        self._timestamps.append(now)
        while self._timestamps and now - self._timestamps[0] > self.window_sec:
            self._timestamps.popleft()

    def flush(self):
        """Call periodically (or after a pause) to fire pending gesture."""
        if not self._timestamps:
            return
        now = time.time()
        if now - self._timestamps[-1] >= self.window_sec:
            count = len(self._timestamps)
            self._timestamps.clear()
            if self._on_gesture_callback:
                self._on_gesture_callback(count)
