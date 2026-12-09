"""Turns raw EEG into a single number: how strong the alpha waves are.

    alpha ratio = power between 8 and 12 Hz  /  power between 4 and 30 Hz

Alpha waves (8-12 Hz) grow when you close your eyes and relax. Dividing by the total power gives
a ratio between 0 and 1 that does not depend on the headset, the gain or how well the electrodes
touch the skin, so it compares well between people and devices.

The meter keeps the last 4 seconds of every chosen channel and computes a new ratio every
0.25 seconds, averaged over the channels. Alpha comes and goes in bursts even with closed eyes,
and a single short window measures it roughly: on real HALO recordings 4 s separated eyes open
from closed clearly better than 2 s (d' 1.8 vs 1.3) and halved the jitter of the calm bar, at the
cost of reacting about a second later.

Same steps as ChristmasTree/BrainAccess/AlphaMeter.swift in the iOS app. Change both together.
"""

import math

import numpy as np

from .eeg_chunk import EegChunk


class AlphaMeter:
    ALPHA_BAND = (8.0, 12.0)        # Hz
    TOTAL_BAND = (4.0, 30.0)        # Hz; below 4 Hz is mostly movement and sweat
    WINDOW_SECONDS = 4.0            # How much signal each estimate looks at
    UPDATE_EVERY_SECONDS = 0.25     # How often a new estimate comes out

    def __init__(self, channels: list[str]):
        # The channels this meter listens to, e.g. ["O1", "O2"].
        self.channels = channels

        # The last WINDOW_SECONDS of signal, one buffer per channel.
        self.buffers: list[list[float]] = [[] for _ in channels]
        self.sample_rate = 250
        self.samples_since_last_estimate = 0

        # Only for the test bench's lab panel: the ratio of each channel at the last estimate.
        # (The iOS app only needs the average.)
        self.channel_ratios: dict[str, float] = {}

    def add(self, chunk: EegChunk) -> float | None:
        """Adds a chunk of EEG. Returns a new alpha ratio every UPDATE_EVERY_SECONDS, otherwise None."""
        self.sample_rate = chunk.srate
        window_length = int(self.WINDOW_SECONDS * self.sample_rate)

        # 1. Copy the samples of our channels into their buffers.
        for buffer_index, label in enumerate(self.channels):
            if label not in chunk.channels:
                continue
            column = chunk.channels.index(label)

            buffer = self.buffers[buffer_index]
            buffer.extend(float(value) for value in chunk.samples[:, column])

            # Keep only the newest `window_length` samples.
            excess = len(buffer) - window_length
            if excess > 0:
                del buffer[:excess]

        # 2. Is it time for a new estimate?
        # Subtract rather than reset to 0, so the leftover samples count towards the next estimate
        # and estimates come every 0.25 s on average, whatever the chunk size.
        update_every = int(self.UPDATE_EVERY_SECONDS * self.sample_rate)
        self.samples_since_last_estimate += chunk.sample_count
        if self.samples_since_last_estimate < update_every:
            return None
        self.samples_since_last_estimate -= update_every

        # 3. Alpha ratio of every full buffer, averaged.
        full = [(label, buffer) for label, buffer in zip(self.channels, self.buffers)
                if len(buffer) == window_length]
        if not full:
            return None   # Still filling the first 4 seconds.

        self.channel_ratios = {label: self.alpha_ratio(buffer) for label, buffer in full}
        ratios = list(self.channel_ratios.values())
        return sum(ratios) / len(ratios)

    # ── Band power ───────────────────────────────────────────────────────────

    def alpha_ratio(self, signal: list[float]) -> float:
        prepared = self.remove_mean_and_taper(np.asarray(signal))

        # Frequency resolution of a 4-second window is 1 / 4 s = 0.25 Hz.
        step = 1.0 / self.WINDOW_SECONDS

        alpha_power = 0.0
        total_power = 0.0
        frequency = self.TOTAL_BAND[0]
        while frequency <= self.TOTAL_BAND[1] + 1e-9:
            power = self.power_at(frequency, prepared)
            total_power += power
            if self.ALPHA_BAND[0] <= frequency <= self.ALPHA_BAND[1]:
                alpha_power += power
            frequency += step
        return alpha_power / total_power if total_power > 0 else 0.0

    def power_at(self, frequency: float, signal: np.ndarray) -> float:
        """How much of one frequency the signal contains: correlate it with a cosine and a sine of
        that frequency (this is a single bin of a Fourier transform)."""
        n = np.arange(len(signal))
        phase = 2 * math.pi * frequency * n / self.sample_rate
        cosine_sum = float(np.sum(signal * np.cos(phase)))
        sine_sum = float(np.sum(signal * np.sin(phase)))
        return cosine_sum * cosine_sum + sine_sum * sine_sum

    @staticmethod
    def remove_mean_and_taper(signal: np.ndarray) -> np.ndarray:
        """Removes the DC offset and fades the window in and out (Hann window), so the cut edges of
        the 4-second window do not leak power into every frequency."""
        n = np.arange(len(signal))
        hann = 0.5 - 0.5 * np.cos(2 * math.pi * n / (len(signal) - 1))
        return (signal - signal.mean()) * hann
