"""Learns this person's alpha level, in three steps:

  1. Signal check - every electrode we use must touch the skin for 3 seconds in a row.
                    Starts by itself as soon as the headset streams.
  2. Eyes open    - 10 seconds of alpha with the eyes open  (the "not relaxed" level).
  3. Eyes closed  - 10 seconds of alpha with the eyes closed (the "relaxed" level).
                    Steps 2 and 3 wait until the player taps to start them.

Like ChristmasTree, it knows nothing about headsets: it receives an alpha ratio four times a
second, plus whether the electrodes are touching the skin.

Same rules as ChristmasTree/Game/Calibration.swift in the iOS app. Change both together.
"""

from enum import IntEnum


class Step(IntEnum):
    SIGNAL_CHECK = 1
    EYES_OPEN = 2
    EYES_CLOSED = 3
    DONE = 4


class Calibration:
    # ── Settings ─────────────────────────────────────────────────────────────
    SIGNAL_CHECK_SECONDS = 3.0
    RECORD_SECONDS = 10.0

    # Readings from the start of each recording are skipped: the eyes are still opening or
    # closing, and the meter's 4-second window still holds signal from before the tap.
    SETTLE_SECONDS = 4.0

    def __init__(self):
        self.step = Step.SIGNAL_CHECK

        # In the eyes-open and eyes-closed steps: False while waiting for the tap, True while recording.
        self.is_recording = False

        # Time spent in the current step (for the countdown ring).
        self.seconds_in_step = 0.0

        # The results: average alpha ratio with eyes open and with eyes closed.
        self.eyes_open_alpha: float | None = None
        self.eyes_closed_alpha: float | None = None

        self.readings: list[float] = []

    @property
    def is_waiting_for_tap(self) -> bool:
        return self.step in (Step.EYES_OPEN, Step.EYES_CLOSED) and not self.is_recording

    # ── Actions ──────────────────────────────────────────────────────────────

    def start_recording(self) -> None:
        """The player tapped "Eyes open" or "Eyes closed"."""
        if not self.is_waiting_for_tap:
            return
        self.is_recording = True
        self.seconds_in_step = 0.0
        self.readings = []

    def update(self, alpha_ratio: float, signal_good: bool, seconds: float) -> bool:
        """Call with every new alpha ratio. Returns True when a step has just finished."""
        if self.step == Step.SIGNAL_CHECK:
            # The clock restarts whenever an electrode loses contact.
            self.seconds_in_step = self.seconds_in_step + seconds if signal_good else 0.0
            if self.seconds_in_step < self.SIGNAL_CHECK_SECONDS:
                return False
            self._move_to(Step.EYES_OPEN)
            return True

        if self.step in (Step.EYES_OPEN, Step.EYES_CLOSED):
            if not self.is_recording:
                return False   # Waiting for the tap.

            self.seconds_in_step += seconds
            if self.seconds_in_step > self.SETTLE_SECONDS and signal_good:
                self.readings.append(alpha_ratio)
            if self.seconds_in_step < self.RECORD_SECONDS:
                return False

            # No clean reading at all (electrodes kept losing contact)? Record this step again.
            if not self.readings:
                self.seconds_in_step = 0.0
                return False

            average = sum(self.readings) / len(self.readings)
            if self.step == Step.EYES_OPEN:
                self.eyes_open_alpha = average
                self._move_to(Step.EYES_CLOSED)
            else:
                self.eyes_closed_alpha = average
                self._move_to(Step.DONE)
            return True

        return False   # DONE

    def _move_to(self, next_step: Step) -> None:
        self.step = next_step
        self.is_recording = False
        self.seconds_in_step = 0.0
        self.readings = []
