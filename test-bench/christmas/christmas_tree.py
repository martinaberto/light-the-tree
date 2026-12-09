"""The rules of the game. Knows nothing about headsets: four times a second it receives the latest
alpha ratio and decides which lights are on.

"Relaxation" is where your alpha is between your two calibration levels:
  0 = your eyes-open alpha,  1 = your eyes-closed alpha.

Hold relaxation above the next level for a moment and the next colour lights up, all bulbs of
that colour together. Lit bulbs stay lit. After all four colours, the star.

Same rules as ChristmasTree/Game/ChristmasTree.swift in the iOS app. Change both together.
"""

# The four bulb colours, in the order they light up.
BULB_COLORS = ["red", "teal", "purple", "yellow"]


class ChristmasTree:
    # ── Settings (tune these if the game feels too easy or too hard) ────────

    # Relaxation needed for each colour, in BULB_COLORS order: red, teal, purple, yellow.
    COLOR_LEVELS = [0.2, 0.4, 0.6, 0.8]
    COLOR_HOLD_SECONDS = 2.0

    # Relaxation needed for the star, once every colour is lit.
    STAR_LEVEL = 0.9
    STAR_HOLD_SECONDS = 4.0

    # Readings from the first seconds are skipped: the player is still settling in, and the
    # meter's 4-second window still holds signal from before the game started.
    WARM_UP_SECONDS = 4.0

    # 0...1: how strongly each new reading moves the smoothed value. Lower = steadier, slower.
    SMOOTHING = 0.3

    # Some people's alpha barely changes when they close their eyes. The distance between the
    # two calibration levels is never taken as less than 20% of the eyes-open level.
    MINIMUM_ALPHA_RISE = 0.2

    # The bulbs, row by row from the top of the tree.
    LAYOUT = [
        ["yellow"],
        ["red", "teal"],
        ["yellow", "purple", "yellow"],
        ["red", "teal", "yellow", "purple"],
        ["yellow", "red", "teal", "yellow", "purple"],
        ["yellow", "red", "teal", "yellow", "purple", "yellow"],
        ["red", "teal", "yellow", "purple", "yellow", "red", "teal"],
        ["yellow", "purple", "yellow", "red", "teal", "yellow", "purple", "yellow"],
    ]
    BULB_COUNT = sum(len(row) for row in LAYOUT)   # 36

    def __init__(self, eyes_open_alpha: float, eyes_closed_alpha: float):
        self.eyes_open_alpha = eyes_open_alpha
        self.eyes_closed_alpha = eyes_closed_alpha

        # How many colours are lit (0...4).
        self.lit_colors = 0
        self.star_lit = False

        # 0...1, see the explanation at the top.
        self.relaxation = 0.0
        self.smoothed_alpha: float | None = None

        # For the win screen.
        self.elapsed_seconds = 0.0

        self._seconds_above_next_level = 0.0

    def is_lit(self, color: str) -> bool:
        return BULB_COLORS.index(color) < self.lit_colors

    @property
    def lit_bulbs(self) -> int:
        return sum(1 for row in self.LAYOUT for color in row if self.is_lit(color))

    # ── Update ───────────────────────────────────────────────────────────────

    def update(self, alpha_ratio: float, seconds: float) -> str | None:
        """Call with every new alpha ratio. `seconds` is the time since the previous reading.
        Returns the colour that has just lit up, "star", or None."""
        if self.star_lit:
            return None   # The game is won.
        self.elapsed_seconds += seconds
        if self.elapsed_seconds <= self.WARM_UP_SECONDS:
            return None

        # 1. Smooth: move part of the way towards the new reading.
        previous = self.smoothed_alpha if self.smoothed_alpha is not None else alpha_ratio
        smoothed = previous + self.SMOOTHING * (alpha_ratio - previous)
        self.smoothed_alpha = smoothed

        # 2. Relaxation: 0 at the eyes-open level, 1 at the eyes-closed level.
        alpha_range = max(self.eyes_closed_alpha - self.eyes_open_alpha,
                          self.eyes_open_alpha * self.MINIMUM_ALPHA_RISE)
        self.relaxation = min(1.0, max(0.0, (smoothed - self.eyes_open_alpha) / alpha_range))

        # 3. The next light: the next colour, or the star when every colour is lit.
        all_colors_lit = self.lit_colors == len(BULB_COLORS)
        level = self.STAR_LEVEL if all_colors_lit else self.COLOR_LEVELS[self.lit_colors]
        hold_seconds = self.STAR_HOLD_SECONDS if all_colors_lit else self.COLOR_HOLD_SECONDS

        if self.relaxation >= level:
            self._seconds_above_next_level += seconds
        else:
            self._seconds_above_next_level = 0.0
        if self._seconds_above_next_level < hold_seconds:
            return None
        self._seconds_above_next_level = 0.0

        if all_colors_lit:
            self.star_lit = True
            return "star"
        color = BULB_COLORS[self.lit_colors]
        self.lit_colors += 1
        return color
