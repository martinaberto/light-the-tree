"""Signal check from the signal itself.

Board's contact column stayed "in contact" even with O1 lifted off the skin, so the test bench also
judges every electrode by the size of its EEG (1-40 Hz, so neither the slow drift of dry
electrodes nor 50 Hz mains hum counts) over the last second:

  - above MAX_RMS_MICROVOLTS: off the skin, or moving (lifting O1 gave 1000-30000 µV)
  - below MIN_RMS_MICROVOLTS: no EEG. O1 pushed off the skin sat stuck at the amplifier's limit
    (0 µV), then gave 1-3 µV of amplifier noise. Noise like that reads as alpha ~0.19, above a
    typical eyes-open level, so it would light the tree.

A good O1/O2 on a HALO stayed between 3.5 and about 120 µV over 45 minutes, blinks and jaw clenching
included. (Fp1/Fp2 can be quieter, so they may show BAD now and then; the game does not use them.)

After a bad second, an electrode counts as good again only when it has been within the limits for
RECOVERY_SECONDS: the alpha meter looks at the last 4 s, so its numbers stay spoilt for a while,
and a headset that has just been put back keeps settling for a few seconds. In a test where O1 was
pushed off and put back, 3 s let one light through, 4 s none; 5 s leaves a margin.

Same check as ChristmasTree/BrainAccess/SignalCheck.swift in the iOS app. Change both together.
"""

import numpy as np

MAX_RMS_MICROVOLTS = 200.0
MIN_RMS_MICROVOLTS = 3.0
LOW_HZ, HIGH_HZ = 1.0, 40.0
WINDOW_SECONDS = 1.0
RECOVERY_SECONDS = 5.0


def eeg_rms(signal: np.ndarray, srate: int) -> np.ndarray:
    """RMS per column of the 1-40 Hz part, after removing the best straight line (drift)."""
    n = len(signal)
    t = np.arange(n, dtype=float)
    slope, offset = np.polyfit(t, signal, 1)
    flat = signal - (np.outer(t, slope) + offset)
    spectrum = np.fft.rfft(flat, axis=0)
    frequency = np.fft.rfftfreq(n, 1 / srate)
    spectrum[(frequency < LOW_HZ) | (frequency > HIGH_HZ)] = 0
    return np.sqrt(np.mean(np.fft.irfft(spectrum, n, axis=0) ** 2, axis=0))


class SignalCheck:
    def __init__(self, srate: int):
        self.srate = srate
        self.length = int(WINDOW_SECONDS * srate)
        self.buffer: np.ndarray | None = None
        self.good_samples: np.ndarray | None = None   # per electrode: samples in a row within limits

    def add(self, samples: np.ndarray) -> list[bool]:
        """Adds a chunk (one row per sample, one column per electrode). Returns, per electrode,
        whether its signal has looked like EEG for the last RECOVERY_SECONDS."""
        columns = samples.shape[1]
        if self.buffer is None or self.buffer.shape[1] != columns:
            self.buffer = samples[-self.length:].astype(float)
            self.good_samples = np.zeros(columns)
        else:
            self.buffer = np.vstack([self.buffer, samples])[-self.length:]
        if len(self.buffer) < self.length:                 # the first second: nothing to judge yet
            return [False] * columns
        rms = eeg_rms(self.buffer, self.srate)
        within = (rms >= MIN_RMS_MICROVOLTS) & (rms <= MAX_RMS_MICROVOLTS)
        self.good_samples = np.where(within, self.good_samples + len(samples), 0)
        return [bool(g >= RECOVERY_SECONDS * self.srate) for g in self.good_samples]
