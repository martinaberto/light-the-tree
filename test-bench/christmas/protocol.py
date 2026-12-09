"""Guided recording (test bench only): a fixed plan of eyes-open and eyes-closed blocks, plus a
few disturbances, with a spoken instruction at each switch so it can be followed with eyes closed.

The steps are timed on the recording's own clock (samples received), and each one writes a
marker "protocol <kind> <round>" at the exact moment it starts. tools/analyze.py reads them.
"""

from dataclasses import dataclass

ROUNDS = 5
BLOCK_SECONDS = 30.0       # each eyes-open and eyes-closed block
EXTRA_SECONDS = 15.0       # blinks, jaw, O1 off


@dataclass(frozen=True)
class ProtocolStep:
    kind: str          # get_ready, eyes_open, eyes_closed, blinks, jaw, o1_off, o1_back
    round: int         # 1..ROUNDS for the eyes blocks, 0 otherwise
    seconds: float
    label: str         # shown in the lab panel
    say: str           # spoken by the browser


def plan() -> list[ProtocolStep]:
    steps = [ProtocolStep("get_ready", 0, 5.0, "Get ready",
                          "Get ready. Sit comfortably, relax your shoulders, and keep your head still.")]
    for round in range(1, ROUNDS + 1):
        steps.append(ProtocolStep("eyes_open", round, BLOCK_SECONDS, f"Eyes open ({round}/{ROUNDS})",
                                  "Open your eyes, and look at the screen."))
        steps.append(ProtocolStep("eyes_closed", round, BLOCK_SECONDS, f"Eyes closed ({round}/{ROUNDS})",
                                  "Close your eyes."))
    steps += [
        ProtocolStep("blinks", 0, EXTRA_SECONDS, "Blink normally",
                     "Open your eyes, and blink normally, a little more than usual."),
        ProtocolStep("jaw", 0, EXTRA_SECONDS, "Clench your jaw on and off",
                     "Clench your jaw, on and off, about once a second."),
        ProtocolStep("o1_off", 0, EXTRA_SECONDS, "Lift O1 off the skin",
                     "Relax your jaw. Now lift the O1 electrode, at the back left, off your skin."),
        ProtocolStep("o1_back", 0, 10.0, "Put O1 back",
                     "Put it back, and keep still."),
    ]
    return steps


class Protocol:
    def __init__(self, started_at: float):
        self.steps = plan()
        self.index = 0
        self.step_started_at = started_at

    @property
    def step(self) -> ProtocolStep:
        return self.steps[self.index]

    @property
    def total_seconds(self) -> float:
        return sum(s.seconds for s in self.steps)

    def seconds_left(self, now: float) -> float:
        return max(0.0, self.step.seconds - (now - self.step_started_at))

    def update(self, now: float) -> ProtocolStep | None | bool:
        """Call with the recording time. Returns the new step when one starts, True when the
        plan has finished, otherwise None."""
        if now - self.step_started_at < self.step.seconds:
            return None
        self.step_started_at += self.step.seconds
        self.index += 1
        if self.index >= len(self.steps):
            return True
        return self.step
