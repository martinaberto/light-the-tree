"""Replays a recorded session through the algorithm and shows how well it worked.

    pixi run analyze                                  the newest recording
    pixi run analyze recordings/2026-12-08_10-15-00_BA-HALO-108
    pixi run analyze <folder> --channels O1,O2,Fp1     try other channels on the same data

What it prints:
  1. Per electrode: mean alpha ratio during the eyes-open and eyes-closed recordings, how much
     higher it was with eyes closed (EC/EO), and how clearly the two differ (separation:
     difference / spread; above ~1 is a clear difference, below ~0.5 the game will struggle).
  2. The game replayed with the current settings in christmas/*.py, using the taps and button
     presses from the session. Change a setting, run this again, and compare.

It also saves alpha.png next to the recording.
"""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from christmas.alpha_meter import AlphaMeter          # noqa: E402
from christmas.calibration import Calibration, Step   # noqa: E402
from christmas.christmas_tree import ChristmasTree    # noqa: E402
from christmas.eeg_chunk import EegChunk              # noqa: E402
from christmas.signal_check import SignalCheck        # noqa: E402

RECORDINGS = Path(__file__).resolve().parents[1] / "recordings"


# ── Loading ──────────────────────────────────────────────────────────────────

class Recording:
    def __init__(self, folder: Path):
        self.folder = folder
        with open(folder / "eeg.csv", newline="") as f:
            reader = csv.reader(f)
            header = next(reader)
            rows = np.array([[float(v) for v in row] for row in reader if row])
        self.electrodes = [h for h in header[1:] if not h.startswith("contact_")]
        n = len(self.electrodes)
        if rows.size == 0:
            rows = np.zeros((0, 1 + 2 * n))
        self.time = rows[:, 0]
        self.signal = rows[:, 1:1 + n]
        self.contact = rows[:, 1 + n:1 + 2 * n] > 0.5
        self.srate = round(1 / np.median(np.diff(self.time))) if len(self.time) > 1 else 250

        with open(folder / "markers.csv", newline="") as f:
            self.markers = [(float(row["time_s"]), row["event"]) for row in csv.DictReader(f)]

        self.alpha_channels = self.electrodes
        self.chunk_size = 25          # if the recording does not say
        for _, event in self.markers:
            if event.startswith("start ") and "alpha_channels=" in event:
                self.alpha_channels = event.split("alpha_channels=")[1].split()
            if event.startswith("chunk_size "):
                self.chunk_size = int(event.split()[1])

    def chunks(self, size: int, channels: list[str]):
        """The signal again as EegChunks of `size` samples, with the time at the end of each."""
        columns = [self.electrodes.index(c) for c in channels]
        signal_check = SignalCheck(self.srate)   # as live (older recordings were made without it)
        for start in range(0, len(self.time) - size + 1, size):
            rows = slice(start, start + size)
            looks_like_eeg = signal_check.add(self.signal[rows][:, columns])
            contact = [bool(self.contact[rows, col].all()) and ok for col, ok in zip(columns, looks_like_eeg)]
            yield (start + size) / self.srate, EegChunk(channels=channels, samples=self.signal[rows][:, columns],
                                                         contact=contact, srate=self.srate)


def alpha_over_time(rec: Recording, channels: list[str], chunk_size: int):
    """Times, average alpha ratio, per-channel ratios, and whether all channels had contact."""
    meter = AlphaMeter(channels)
    times, ratios, per_channel, good = [], [], [], []
    for t, chunk in rec.chunks(chunk_size, channels):
        ratio = meter.add(chunk)
        if ratio is not None:
            times.append(t)
            ratios.append(ratio)
            per_channel.append([meter.channel_ratios.get(c, np.nan) for c in channels])
            good.append(all(chunk.contact))
    return np.array(times), np.array(ratios), np.array(per_channel).reshape(-1, len(channels)), np.array(good, bool)


# ── 1. How different are eyes open and eyes closed? ──────────────────────────

def recording_windows(rec: Recording) -> dict[str, list[tuple[float, float]]]:
    """The eyes-open and eyes-closed recordings in the session, from tap to done, without the
    settle time at the start (like Calibration does)."""
    windows = {"eyes_open": [], "eyes_closed": []}
    started = {}
    for t, event in rec.markers:
        if event.startswith("tap record "):
            started[event.split()[-1]] = t
        elif event.startswith("calibration eyes_open done") and "eyes_open" in started:
            windows["eyes_open"].append((started.pop("eyes_open") + Calibration.SETTLE_SECONDS, t))
        elif event.startswith("calibration eyes_closed done") and "eyes_closed" in started:
            windows["eyes_closed"].append((started.pop("eyes_closed") + Calibration.SETTLE_SECONDS, t))
        elif event == "calibration restart":
            started = {}
    return windows


MARKED_SETTLE_SECONDS = 3.0   # skipped at the start of each marked block (eyes still adjusting)


def marked_windows(rec: Recording) -> dict[str, list[tuple[float, float]]]:
    """Eyes-open and eyes-closed blocks marked during the session: by the guided recording
    ("protocol eyes_closed 2") or by a typed note starting with "eyes open" / "eyes closed".
    A block lasts until the next protocol marker or note. Typed notes land a few seconds late."""
    windows = {"eyes_open": [], "eyes_closed": []}
    current = None   # (kind, start)
    end_of_recording = float(rec.time[-1]) if len(rec.time) else 0.0
    for t, event in rec.markers + [(end_of_recording, "end")]:
        text = event.lower()
        kind = None
        if text.startswith("protocol "):
            word = text.split()[1]
            kind = word if word in windows else "other"
        elif text.startswith("note "):
            note = text[5:]
            kind = ("eyes_open" if note.startswith("eyes open") else
                    "eyes_closed" if note.startswith("eyes closed") else "other")
        elif text in ("end", "calibration restart") or text.startswith("lighting start"):
            kind = "other"
        if kind is None:
            continue
        if current and current[0] in windows and t - current[1] > MARKED_SETTLE_SECONDS + 1:
            windows[current[0]].append((current[1] + MARKED_SETTLE_SECONDS, t))
        current = (kind, t)
    return windows


def separation_table(rec: Recording, channels: list[str], chunk_size: int) -> None:
    sources = [("Calibration recordings", recording_windows(rec)),
               ('Marked blocks (guided recording, or notes "eyes open" / "eyes closed")', marked_windows(rec))]
    shown = False
    for title, windows in sources:
        if not windows["eyes_open"] or not windows["eyes_closed"]:
            continue
        seconds = {k: sum(b - a for a, b in v) for k, v in windows.items()}
        print(f"{title}: {len(windows['eyes_open'])} eyes-open blocks ({seconds['eyes_open']:.0f} s), "
              f"{len(windows['eyes_closed'])} eyes-closed blocks ({seconds['eyes_closed']:.0f} s)")
        separation_rows(rec, channels, chunk_size, windows)
        shown = True
    if not shown:
        print("No eyes-open and eyes-closed recordings in this session, so no comparison.\n")


def separation_rows(rec: Recording, channels: list[str], chunk_size: int, windows: dict) -> None:

    # Every electrode on its own, then the chosen channels together.
    rows = [(e, [e]) for e in rec.electrodes] + [(f"average of {'+'.join(channels)}", channels)]
    print(f"{'':28}{'eyes open':>10}{'eyes closed':>13}{'EC/EO':>8}{'separation':>12}")
    for name, chans in rows:
        times, ratios, _, good = alpha_over_time(rec, chans, chunk_size)

        def values(kind):
            inside = np.zeros(len(times), bool)
            for start, end in windows[kind]:
                inside |= (times > start) & (times <= end)
            return ratios[inside & good]

        eo, ec = values("eyes_open"), values("eyes_closed")
        if len(eo) == 0 or len(ec) == 0:
            print(f"{name:28}   (no readings with skin contact)")
            continue
        spread = np.sqrt((eo.var() + ec.var()) / 2) or 1e-9
        marker = "  <- used by the game" if name.startswith("average") else ""
        print(f"{name:28}{eo.mean():>10.3f}{ec.mean():>13.3f}{ec.mean() / eo.mean():>7.2f}x"
              f"{(ec.mean() - eo.mean()) / spread:>12.2f}{marker}")
    print("separation = (EC - EO) / spread. Above ~1: clear. Below ~0.5: the game will struggle.\n")


# ── 2. The game, replayed ────────────────────────────────────────────────────

def replay_game(rec: Recording, channels: list[str], chunk_size: int, verbose: bool = True) -> dict:
    """Runs Calibration and ChristmasTree again on the recording, with the taps and presses from
    the session's markers, and the settings as they are now in christmas/*.py."""
    meter = AlphaMeter(channels)
    calibration = Calibration()
    tree: ChristmasTree | None = None
    paused = False
    actions = [(t, e) for t, e in rec.markers
               if e.startswith(("tap record", "calibration restart", "lighting start", "pause", "resume"))]
    live_lights = [(t, e) for t, e in rec.markers if e.startswith("lit ")]
    log = []
    result = {"eyes_open_alpha": None, "eyes_closed_alpha": None, "lights": [], "won_at": None}

    for t, chunk in rec.chunks(chunk_size, channels):
        # A marker at time T was written between the chunk ending at T and the next one.
        # With other settings than in the session, the replayed calibration can be behind the
        # recorded taps: a tap or "Start lighting" then waits until it can apply.
        while actions and actions[0][0] < t:
            at, event = actions[0]
            if event.startswith("tap record"):
                if not calibration.is_waiting_for_tap:
                    break   # try again at the next chunk
                calibration.start_recording()
            elif event == "calibration restart":
                calibration, tree = Calibration(), None
            elif event.startswith("lighting start"):
                if calibration.step != Step.DONE:
                    break
                tree = ChristmasTree(calibration.eyes_open_alpha, calibration.eyes_closed_alpha)
                log.append(f"{t:7.1f}s  lighting starts (EO {tree.eyes_open_alpha:.3f}, EC {tree.eyes_closed_alpha:.3f})")
            elif event in ("pause", "resume"):
                paused = event == "pause"
            if t - at > 0.5:
                log.append(f"{t:7.1f}s  ('{event.split(' EO=')[0]}' applied {t - at:.1f} s later than in the session)")
            actions.pop(0)

        ratio = meter.add(chunk)
        if ratio is None:
            continue
        seconds = AlphaMeter.UPDATE_EVERY_SECONDS
        if tree is None:
            if calibration.update(ratio, all(chunk.contact), seconds):
                if calibration.step == Step.EYES_OPEN:
                    log.append(f"{t:7.1f}s  signal check passed")
                elif calibration.step == Step.EYES_CLOSED:
                    log.append(f"{t:7.1f}s  eyes open recorded:   alpha {calibration.eyes_open_alpha:.3f}")
                elif calibration.step == Step.DONE:
                    log.append(f"{t:7.1f}s  eyes closed recorded: alpha {calibration.eyes_closed_alpha:.3f}")
                    result["eyes_open_alpha"] = calibration.eyes_open_alpha
                    result["eyes_closed_alpha"] = calibration.eyes_closed_alpha
        elif not paused and all(chunk.contact):     # bad signal: skipped, as live
            lit = tree.update(ratio, seconds)
            if lit:
                result["lights"].append((t, lit))
                log.append(f"{t:7.1f}s  {'STAR' if lit == 'star' else lit + ' bulbs'} lit (relaxation {tree.relaxation:.2f})")
                if lit == "star":
                    result["won_at"] = t
                    tree = None   # stop, like the app does on the win screen

    if verbose:
        print("Game replayed with the current settings:")
        print("\n".join(log) if log else "   (nothing happened)")
        if live_lights:
            print("\nDuring the live session:")
            for t, e in live_lights:
                print(f"{t:7.1f}s  {e}")
        print()
    return result


# ── Plot ─────────────────────────────────────────────────────────────────────

def plot(rec: Recording, channels: list[str], chunk_size: int, game: dict) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    times, ratios, per_channel, good = alpha_over_time(rec, channels, chunk_size)
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(13, 7), sharex=True, gridspec_kw={"height_ratios": [2, 1]})

    windows = recording_windows(rec)
    for kind, blocks in marked_windows(rec).items():
        windows[kind] = windows[kind] + blocks
    for start, end in windows["eyes_open"]:
        top.axvspan(start, end, color="#9AA4B8", alpha=0.15, label="eyes-open recording")
    for start, end in windows["eyes_closed"]:
        top.axvspan(start, end, color="#F4C24D", alpha=0.15, label="eyes-closed recording")

    top.plot(times, ratios, color="#2E8A76", lw=1.2, label=f"alpha ratio ({'+'.join(channels)})")
    if len(times):
        top.plot(times[~good], ratios[~good], "x", color="#EE6B5D", ms=4, label="no skin contact")
    eo, ec = game["eyes_open_alpha"], game["eyes_closed_alpha"]
    if eo is not None and ec is not None:
        top.axhline(eo, color="#56607a", lw=1, label=f"EO {eo:.3f}")
        top.axhline(ec, color="#C9971A", lw=1, label=f"EC {ec:.3f}")
        alpha_range = max(ec - eo, eo * ChristmasTree.MINIMUM_ALPHA_RISE)
        for level, color in zip(ChristmasTree.COLOR_LEVELS, ["#EE6B5D", "#52DFC0", "#A79CFF", "#F5C34F"]):
            top.axhline(eo + level * alpha_range, color=color, lw=0.8, ls="--")
        top.axhline(eo + ChristmasTree.STAR_LEVEL * alpha_range, color="#C9971A", lw=0.8, ls=":")
    for t, lit in game["lights"]:
        top.axvline(t, color="#333", lw=0.6)
        top.text(t, top.get_ylim()[1], " " + lit, rotation=90, va="top", fontsize=8)
    for t, event in rec.markers:
        if event.startswith(("note ", "demo eyes", "lighting start", "pause", "resume")):
            top.axvline(t, color="#888", lw=0.6, ls=":")
            top.text(t, top.get_ylim()[0], " " + event.split(" EO=")[0], rotation=90, va="bottom", fontsize=7, color="#666")

    handles, labels = top.get_legend_handles_labels()
    unique = dict(zip(labels, handles))
    top.legend(unique.values(), unique.keys(), loc="upper left", fontsize=8)
    top.set_ylabel("alpha ratio")
    top.set_title(rec.folder.name)

    for column, channel in enumerate(channels):
        bottom.plot(times, per_channel[:, column], lw=0.9, label=channel)
    bottom.legend(loc="upper left", fontsize=8, ncol=max(1, len(channels)))
    bottom.set_ylabel("per channel")
    bottom.set_xlabel("time (s)")

    fig.tight_layout()
    path = rec.folder / "alpha.png"
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", help="a folder in recordings/ (default: the newest)")
    parser.add_argument("--channels", help="comma-separated electrodes to use instead of the recorded ones")
    parser.add_argument("--chunk", type=int, help="samples per chunk when replaying (default: as recorded)")
    parser.add_argument("--no-plot", action="store_true")
    args = parser.parse_args()

    if args.folder:
        folder = Path(args.folder)
    else:
        folders = sorted(p for p in RECORDINGS.glob("*") if (p / "eeg.csv").exists()) if RECORDINGS.exists() else []
        if not folders:
            sys.exit("No recordings yet. Run `pixi run start`, connect, and play a round first.")
        folder = folders[-1]

    rec = Recording(folder)
    channels = args.channels.split(",") if args.channels else rec.alpha_channels
    unknown = [c for c in channels if c not in rec.electrodes]
    if unknown:
        sys.exit(f"Not in this recording: {', '.join(unknown)}. Electrodes: {', '.join(rec.electrodes)}")
    chunk_size = args.chunk or rec.chunk_size

    print(f"\n{folder.name}: {len(rec.time) / rec.srate:.0f} s at {rec.srate} Hz, "
          f"electrodes {', '.join(rec.electrodes)}; using {', '.join(channels)}\n")
    separation_table(rec, channels, chunk_size)
    game = replay_game(rec, channels, chunk_size)
    if not args.no_plot:
        print(f"Plot: {plot(rec, channels, chunk_size, game)}")


if __name__ == "__main__":
    main()
