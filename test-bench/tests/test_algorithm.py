"""Checks of the algorithm on known signals and on the simulated headset. Run with `pixi run test`."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from christmas.alpha_meter import AlphaMeter                    # noqa: E402
from christmas.calibration import Calibration, Step             # noqa: E402
from christmas.christmas_tree import ChristmasTree               # noqa: E402
from christmas.eeg_chunk import EegChunk                        # noqa: E402
from christmas.recorder import Recorder                         # noqa: E402
from christmas.simulated_headset import SimulatedHeadset        # noqa: E402

SRATE = 250


def sine_chunks(frequency: float, seconds: float, chunk: int = 25):
    n = np.arange(int(seconds * SRATE))
    signal = 20 * np.sin(2 * math.pi * frequency * n / SRATE)
    for start in range(0, len(n), chunk):
        part = signal[start:start + chunk]
        yield EegChunk(channels=["O1"], samples=part[:, None], contact=[True], srate=SRATE)


def last_ratio(frequency: float) -> float:
    meter = AlphaMeter(["O1"])
    ratios = [r for c in sine_chunks(frequency, AlphaMeter.WINDOW_SECONDS + 1) if (r := meter.add(c)) is not None]
    return ratios[-1]


# ── AlphaMeter ───────────────────────────────────────────────────────────────

def test_pure_alpha_gives_ratio_near_one():
    assert last_ratio(10) > 0.95


def test_beta_and_theta_give_ratio_near_zero():
    assert last_ratio(20) < 0.05
    assert last_ratio(5) < 0.05


@pytest.mark.parametrize("chunk_size", [1, 10, 25, 50])
def test_first_estimate_after_one_window_then_four_per_second(chunk_size):
    meter = AlphaMeter(["O1"])
    times = []
    for i, chunk in enumerate(sine_chunks(10, 20, chunk=chunk_size)):
        if meter.add(chunk) is not None:
            times.append((i + 1) * chunk_size / SRATE)
    assert abs(times[0] - AlphaMeter.WINDOW_SECONDS) < 0.3
    assert abs(np.mean(np.diff(times)) - 0.25) < 0.02


def test_missing_channel_is_ignored():
    meter = AlphaMeter(["O1", "Oz"])      # Oz is not in the chunks
    ratios = [r for c in sine_chunks(10, AlphaMeter.WINDOW_SECONDS + 1) if (r := meter.add(c)) is not None]
    assert ratios and ratios[-1] > 0.95


# ── Calibration ──────────────────────────────────────────────────────────────

def test_signal_check_restarts_when_contact_is_lost():
    c = Calibration()
    for _ in range(8):                      # 2 s good
        c.update(0.3, True, 0.25)
    c.update(0.3, False, 0.25)              # contact lost: clock back to 0
    for _ in range(11):                     # 2.75 s good: not enough
        assert not c.update(0.3, True, 0.25)
    assert c.update(0.3, True, 0.25)        # 3 s
    assert c.step == Step.EYES_OPEN


def test_recordings_wait_for_the_tap():
    c = Calibration()
    for _ in range(12):
        c.update(0.3, True, 0.25)
    assert c.step == Step.EYES_OPEN and c.is_waiting_for_tap
    for _ in range(100):                    # 25 s without a tap: nothing happens
        assert not c.update(0.3, True, 0.25)
    c.start_recording()
    finished = [c.update(0.3, True, 0.25) for _ in range(40)]
    assert finished[-1] and c.step == Step.EYES_CLOSED
    assert abs(c.eyes_open_alpha - 0.3) < 1e-9


# ── A whole game on the simulated headset ────────────────────────────────────

def play_simulated_game(recorder: Recorder | None = None):
    """The simulated person: O1 off for the first 4 s, taps 4 s after each recording becomes
    available, eyes open for the first 10 s of lighting, then closed."""
    sim = SimulatedHeadset()
    meter = AlphaMeter(SimulatedHeadset.CHANNELS)
    calibration = Calibration()
    tree = None
    waiting_since = None
    lighting_seconds = 0.0
    lights = []
    chunks_per_second = SimulatedHeadset.SAMPLE_RATE / SimulatedHeadset.SAMPLES_PER_CHUNK
    def mark(text):
        if recorder:
            recorder.marker(text)

    for i in range(int(240 * chunks_per_second)):
        now = i / chunks_per_second

        # Taps happen between chunks, as in the app.
        if tree is None and calibration.is_waiting_for_tap:
            waiting_since = waiting_since if waiting_since is not None else now
            if now - waiting_since >= 4:
                calibration.start_recording()
                mark(f"tap record {'eyes_open' if calibration.step == Step.EYES_OPEN else 'eyes_closed'}")
                waiting_since = None

        sim.o1_contact = now >= 4
        chunk = sim.next_chunk()
        if recorder:
            recorder.chunk(chunk)
        ratio = meter.add(chunk)
        if ratio is None:
            continue
        if tree is None:
            sim.eyes_closed = calibration.step == Step.EYES_CLOSED and calibration.is_recording
            if calibration.update(ratio, all(chunk.contact), 0.25):
                if calibration.step == Step.EYES_CLOSED:
                    mark(f"calibration eyes_open done EO={calibration.eyes_open_alpha:.4f}")
                if calibration.step == Step.DONE:
                    mark(f"calibration eyes_closed done EC={calibration.eyes_closed_alpha:.4f}")
                    mark("lighting start")
                    tree = ChristmasTree(calibration.eyes_open_alpha, calibration.eyes_closed_alpha)
                    sim.eyes_closed = False
        else:
            lighting_seconds += 0.25
            sim.eyes_closed = lighting_seconds >= 10
            lit = tree.update(ratio, 0.25)
            if lit:
                lights.append((lighting_seconds, lit))
            if tree.star_lit:
                break
    return calibration, tree, lights


def test_simulated_game_is_won_and_nothing_lights_with_eyes_open():
    calibration, tree, lights = play_simulated_game()
    assert calibration.eyes_closed_alpha > calibration.eyes_open_alpha * 1.3
    assert tree is not None and tree.star_lit
    assert [lit for _, lit in lights] == ["red", "teal", "purple", "yellow", "star"]
    assert all(t > 10 for t, _ in lights), f"a light came on while the eyes were open: {lights}"


# ── Recording and replaying ──────────────────────────────────────────────────

def test_recording_replays_to_the_same_calibration(tmp_path):
    from tools.analyze import Recording, replay_game

    recorder = Recorder(tmp_path, "Demo", SimulatedHeadset.CHANNELS, SimulatedHeadset.CHANNELS)
    calibration, _, _ = play_simulated_game(recorder)
    recorder.close()

    rec = Recording(recorder.folder)
    assert rec.electrodes == ["O1", "O2"] and rec.srate == 250
    result = replay_game(rec, rec.alpha_channels, chunk_size=SimulatedHeadset.SAMPLES_PER_CHUNK, verbose=False)
    # eeg.csv keeps 3 decimals (nV), so the replay is a hair off.
    assert abs(result["eyes_open_alpha"] - calibration.eyes_open_alpha) < 1e-3
    assert abs(result["eyes_closed_alpha"] - calibration.eyes_closed_alpha) < 1e-3


# ── Board stream ─────────────────────────────────────────────────────────────

def fake_board_outlet(source_id: str):
    """An LSL stream laid out like BrainAccess Board's for a HALO."""
    import pylsl
    labels = ["O1", "O2", "Fp2", "Fp1", "contact_O1", "contact_O2", "contact_Fp2", "contact_Fp1", "Sample"]
    types = ["EEG"] * 4 + ["CONTACT"] * 4 + ["SAMPLE"]
    info = pylsl.StreamInfo(f"{source_id}_HALO_BrainAccess", "EEG", len(labels), SRATE,
                            pylsl.cf_double64, source_id)
    info.desc().append_child_value("model", "HALO")
    info.desc().append_child("brainaccess").append_child_value("template_name", "template_halo")
    channels = info.desc().append_child("channels")
    for label, kind in zip(labels, types):
        ch = channels.append_child("channel")
        ch.append_child_value("label", label)
        ch.append_child_value("type", kind)
    return pylsl.StreamOutlet(info)


def test_reads_board_stream():
    import threading, time, uuid
    from christmas.headset import Headset, HeadsetError

    source_id = f"BA HALO T{uuid.uuid4().hex[:6]}"
    outlet = fake_board_outlet(source_id)
    headset = Headset()
    for _ in range(5):
        if source_id in headset.scan():
            break
    assert source_id in headset._streams

    headset.connect(source_id)
    assert headset.electrodes == ["O1", "O2", "Fp2", "Fp1"]
    assert headset.alpha_channels() == ["O1", "O2"]
    assert headset.sample_rate == SRATE and headset.names_from == "Board, template template_halo"

    chunks, lost = [], threading.Event()
    headset.start_stream(chunks.append, lost.set)
    time.sleep(1.0)                                 # let the inlet subscribe
    n = 5 * SRATE                                   # 5 s of EEG-sized signal
    for i in range(n):
        wave = 20 * math.sin(2 * math.pi * 10 * i / SRATE)
        outlet.push_sample([10 + wave, 20 + wave, 30 + wave, 40 + wave, 1, 0, 1, 1, i])   # O2 off
    deadline = time.time() + 5
    while sum(c.sample_count for c in chunks) < n and time.time() < deadline:
        time.sleep(0.05)
    headset.disconnect()

    assert sum(c.sample_count for c in chunks) == n
    first = chunks[0]
    assert first.channels == ["O1", "O2", "Fp2", "Fp1"]
    assert first.samples[0].tolist() == [10.0, 20.0, 30.0, 40.0]
    assert first.contact == [False] * 4             # the signal check needs a few seconds first
    assert chunks[-1].contact == [True, False, True, True]
    assert not lost.is_set()

    try:
        headset.connect("BA HALO missing")
        assert False
    except HeadsetError:
        pass
    del outlet


# ── Guided recording ─────────────────────────────────────────────────────────

def test_guided_recording_marks_every_block(tmp_path):
    from pathlib import Path
    from christmas.game import Game
    from christmas.protocol import plan
    from tools.analyze import Recording, marked_windows

    game = Game(recordings_dir=tmp_path)
    game.start_demo()
    with game.lock:
        game.start_protocol()
        total = game.protocol.total_seconds
        folder = Path(game.recorder.folder)
        sim = game.sim
    sim.stop()                                    # drive the demo by hand, faster than real time
    for _ in range(int((total + 2) * 250 / 10)):
        chunk = sim.next_chunk()
        with game.lock:
            game._handle_chunk(chunk)
    with game.lock:
        assert game.protocol is None
        game.recorder.close()

    rec = Recording(folder)
    kinds = [e.split()[1] for _, e in rec.markers if e.startswith("protocol ")]
    assert kinds[0] == "start" and kinds[-1] == "end"
    assert kinds.count("eyes_closed") == 5 and kinds.count("eyes_open") == 5
    windows = marked_windows(rec)
    assert len(windows["eyes_open"]) == 5 and len(windows["eyes_closed"]) == 5
    start, end = windows["eyes_closed"][0]
    assert abs((end - start) - 27.0) < 0.2          # 30 s block minus 3 s settle
    assert len(plan()) == 1 + 10 + 4


# ── Signal check ─────────────────────────────────────────────────────────────

def test_signal_check_flags_huge_and_flat_signals():
    from christmas.signal_check import SignalCheck, RECOVERY_SECONDS
    rng = np.random.default_rng(1)
    seconds = 6
    t = np.arange(seconds * SRATE) / SRATE
    eeg = 20 * np.sin(2 * math.pi * 10 * t) + rng.normal(0, 5, len(t))
    drift = 50_000 * t                                   # dry-electrode drift: must not count
    hum = 30 * np.sin(2 * math.pi * 50 * t)              # mains hum: must not count as EEG
    lifted = rng.normal(0, 3000, len(t))                 # electrode in the air
    noise_only = hum + rng.normal(0, 0.5, len(t))        # no EEG, just amplifier noise and hum
    stuck = np.full(len(t), 562_500.0)                   # stuck at the amplifier's limit
    check = SignalCheck(SRATE)
    signals = np.column_stack([eeg + drift + hum, lifted, noise_only, stuck])
    results = [check.add(signals[i:i + 25]) for i in range(0, len(t), 25)]
    assert results[-1] == [True, False, False, False]
    # A good electrode only counts after the first second plus RECOVERY_SECONDS.
    first_good = (next(i for i, r in enumerate(results) if r[0]) + 1) * 25 / SRATE   # end of that chunk
    assert abs(first_good - (1 + RECOVERY_SECONDS)) < 0.15

    # After a bad moment, it takes RECOVERY_SECONDS of clean signal to count again.
    check.add(np.column_stack([lifted[:25]] * 4))
    assert check.add(signals[:25])[0] is False
