"""One piece of streamed EEG: the same fields as the iOS SDK's `EegChunk`, so the algorithm code
reads the same in Python and Swift."""

from dataclasses import dataclass

import numpy as np


@dataclass
class EegChunk:
    channels: list[str]      # electrode labels, e.g. ["Fp1", "Fp2", "O1", "O2"]
    samples: np.ndarray      # µV, shape (sample_count, len(channels)): one row per sample
    contact: list[bool]      # per channel: is the electrode touching the skin?
    srate: int               # samples per second

    @property
    def sample_count(self) -> int:
        return self.samples.shape[0]
