"""A pretend headset for "Try demo": streams fake O1/O2 EEG whose alpha rises slowly when
`eyes_closed` is True. Same signal as ChristmasTree/BrainAccess/SimulatedHeadset.swift.

Real time: `start()` runs a thread that delivers a chunk every 40 ms, like a headset.
Offline:   `next_chunk()` gives the next chunk immediately (used by the tests).
"""

import math
import random
import threading
import time
from typing import Callable

import numpy as np

from .eeg_chunk import EegChunk


class SimulatedHeadset:
    CHANNELS = ["O1", "O2"]
    SAMPLE_RATE = 250
    SAMPLES_PER_CHUNK = 10

    def __init__(self):
        self.eyes_closed = False
        self.o1_contact = True          # The lab panel can take O1 "off the skin".
        self._time = 0.0
        self._alpha_amplitude = 4.0     # µV of the 10 Hz wave
        self._thread: threading.Thread | None = None
        self._running = False

    # ── Real-time streaming ──────────────────────────────────────────────────

    def start(self, on_chunk: Callable[[EegChunk], None]) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._run, args=(on_chunk,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._running = False
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)

    def _run(self, on_chunk: Callable[[EegChunk], None]) -> None:
        chunk_seconds = self.SAMPLES_PER_CHUNK / self.SAMPLE_RATE
        next_time = time.perf_counter()
        while self._running:
            on_chunk(self.next_chunk())
            next_time += chunk_seconds
            time.sleep(max(0.0, next_time - time.perf_counter()))

    # ── The fake signal ──────────────────────────────────────────────────────

    def next_chunk(self) -> EegChunk:
        samples = np.zeros((self.SAMPLES_PER_CHUNK, len(self.CHANNELS)))
        for row in range(self.SAMPLES_PER_CHUNK):
            for column in range(len(self.CHANNELS)):
                samples[row, column] = self._value()
            self._advance()
        return EegChunk(channels=list(self.CHANNELS), samples=samples,
                        contact=[self.o1_contact, True], srate=self.SAMPLE_RATE)

    def _value(self) -> float:
        noise = sum(random.uniform(-1, 1) for _ in range(3)) * 6
        t = self._time
        return (noise
                + 4 * math.sin(2 * math.pi * 6 * t)                         # theta
                + self._alpha_amplitude * math.sin(2 * math.pi * 10 * t)    # alpha
                + 3 * math.sin(2 * math.pi * 20 * t))                       # beta

    def _advance(self) -> None:
        # Alpha drifts slowly up while the eyes are closed and drops quickly when they open.
        target = 9.0 if self.eyes_closed else 4.0
        speed = 0.0008 if self.eyes_closed else 0.01
        self._alpha_amplitude += (target - self._alpha_amplitude) * speed
        self._time += 1 / self.SAMPLE_RATE
