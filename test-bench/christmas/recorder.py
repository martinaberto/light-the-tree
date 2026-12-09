"""Saves every session to recordings/<date>_<time>_<headset>/ so the algorithm can be re-run on it
later with tools/analyze.py:

  eeg.csv      time_s, one column per electrode (µV), one contact_<electrode> column per electrode (1/0)
  markers.csv  time_s, event       (taps, calibration results, lights, pauses, ...)
  alpha.csv    time_s, screen, alpha_ratio, one ratio column per alpha channel, smoothed_alpha, relaxation

All times count from the first sample of the stream: sample number / sample rate.
"""

import csv
from datetime import datetime
from pathlib import Path

from .eeg_chunk import EegChunk


class Recorder:
    def __init__(self, recordings_dir: Path, device_name: str, electrodes: list[str], alpha_channels: list[str]):
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        safe_name = "".join(c if c.isalnum() else "-" for c in device_name).strip("-")
        self.folder = recordings_dir / f"{stamp}_{safe_name}"
        self.folder.mkdir(parents=True, exist_ok=True)

        self.electrodes = electrodes
        self.alpha_channels = alpha_channels
        self.samples_written = 0
        self.srate = 250

        self._eeg_file = open(self.folder / "eeg.csv", "w", newline="")
        self._eeg = csv.writer(self._eeg_file)
        self._eeg.writerow(["time_s", *electrodes, *[f"contact_{e}" for e in electrodes]])

        self._markers_file = open(self.folder / "markers.csv", "w", newline="")
        self._markers = csv.writer(self._markers_file)
        self._markers.writerow(["time_s", "event"])

        self._alpha_file = open(self.folder / "alpha.csv", "w", newline="")
        self._alpha = csv.writer(self._alpha_file)
        self._alpha.writerow(["time_s", "screen", "alpha_ratio", *[f"ratio_{c}" for c in alpha_channels],
                              "smoothed_alpha", "relaxation"])
        self.marker(f"start device={device_name} electrodes={' '.join(electrodes)} "
                    f"alpha_channels={' '.join(alpha_channels)}")

    @property
    def now(self) -> float:
        """Seconds of signal recorded so far."""
        return self.samples_written / self.srate

    def chunk(self, chunk: EegChunk) -> None:
        if self.samples_written == 0:
            self.marker(f"chunk_size {chunk.sample_count}")
        self.srate = chunk.srate
        contact = [1 if c else 0 for c in chunk.contact]
        for row in chunk.samples:
            self._eeg.writerow([f"{self.now:.4f}", *[f"{v:.3f}" for v in row], *contact])
            self.samples_written += 1

    def marker(self, event: str) -> None:
        self._markers.writerow([f"{self.now:.3f}", event])
        self._markers_file.flush()

    def alpha(self, screen: str, alpha_ratio: float, channel_ratios: dict[str, float],
              smoothed: float | None, relaxation: float | None) -> None:
        self._alpha.writerow([
            f"{self.now:.3f}", screen, f"{alpha_ratio:.5f}",
            *[f"{channel_ratios[c]:.5f}" if c in channel_ratios else "" for c in self.alpha_channels],
            "" if smoothed is None else f"{smoothed:.5f}",
            "" if relaxation is None else f"{relaxation:.4f}",
        ])

    def close(self) -> None:
        self.marker("stop")
        for f in (self._eeg_file, self._markers_file, self._alpha_file):
            f.close()
