"""Connects the pieces and drives the screens, like TreeViewModel.swift in the iOS app:

    headset or demo ──EegChunk──▶ AlphaMeter ──alpha ratio, 4× per second──▶ Calibration, then ChristmasTree

The browser only draws: it asks for `state()` ten times a second and sends the taps back as
actions (see server.py). The game state is behind one lock, because chunks arrive on reader
threads and taps on web-server threads. Headset calls (scan, connect, disconnect) block, so they run
one after another on their own thread, `_headset_worker`, never while the lock is held.

The headset itself is connected in BrainAccess Board; headset.py reads Board's stream.

Extra for the test bench: every session is recorded (recorder.py), and `state()` carries the
numbers behind the screens for the lab panel.
"""

import queue
import traceback
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np

from .alpha_meter import AlphaMeter
from .calibration import Calibration, Step
from .christmas_tree import ChristmasTree, BULB_COLORS
from .eeg_chunk import EegChunk
from .protocol import Protocol
from .headset import Headset, HeadsetError, model_from_name
from .recorder import Recorder
from .simulated_headset import SimulatedHeadset

SLOW_SCAN_SECONDS = 4         # Show tips when nothing has been found for this long.
HISTORY_SECONDS = 60          # Length of the alpha chart in the lab panel.
TRACE_SECONDS = 4             # Length of the raw signal traces in the lab panel.


def band_pass(signal: np.ndarray, srate: int, low: float = 1.0, high: float = 40.0) -> np.ndarray:
    """Lab panel only: the signal between `low` and `high` Hz, one column per electrode, for the
    raw traces and RMS. Dry electrodes drift by thousands of µV while they settle, which would
    hide the EEG. (The alpha meter needs no filter: its taper keeps the drift out of 4-30 Hz.)"""
    n = len(signal)
    t = np.arange(n, dtype=float)
    slope = np.polyfit(t, signal, 1)                        # remove the drift's straight line first
    flat = signal - (np.outer(t, slope[0]) + slope[1])
    spectrum = np.fft.rfft(flat, axis=0)
    frequency = np.fft.rfftfreq(n, 1 / srate)
    spectrum[(frequency < low) | (frequency > high)] = 0
    return np.fft.irfft(spectrum, n, axis=0)


class Game:
    def __init__(self, recordings_dir: Path):
        self.recordings_dir = recordings_dir
        self.lock = threading.RLock()

        self.headset = Headset()
        self.sim: SimulatedHeadset | None = None
        self.recorder: Recorder | None = None

        # What the screens show
        self.screen = "welcome"            # welcome, choosingHeadset, calibration, lighting, won
        self.connection = {"state": "disconnected"}   # + connecting/connected/failed with name/message
        self.calibration = Calibration()
        self.tree: ChristmasTree | None = None
        self.is_paused = False
        self.is_demo = False
        self.device_name = ""              # "BA HALO 108" or "Demo"
        self.found_headsets: list[str] = []
        self.is_scan_slow = False

        # Signal
        self.meter: AlphaMeter | None = None
        self.channels: list[str] = []      # the alpha channels the meter uses
        self.electrodes: list[str] = []    # every streamed electrode
        self.names_from = ""                # where the electrode names came from
        self.contact: dict[str, bool] = {}
        self.alpha_now: float | None = None
        self.protocol: Protocol | None = None   # guided recording, lab panel only

        # Lab panel
        self.history: deque = deque(maxlen=int(HISTORY_SECONDS / AlphaMeter.UPDATE_EVERY_SECONDS))
        self.trace = np.zeros((0, 0))
        self.trace_srate = 250
        self.events: deque = deque(maxlen=20)   # chimes for the browser to play
        self._next_event_id = 1

        # Chunks arrive on reader threads and are processed here, one at a time.
        self._session = 0                  # Increases at every start/stop; old chunks are ignored.
        self._chunks: queue.Queue = queue.Queue()
        self._scanning = False
        threading.Thread(target=self._process_chunks, daemon=True).start()

        # Headset calls, in the order they were asked for.
        self._headset_jobs: queue.Queue = queue.Queue()
        threading.Thread(target=self._headset_worker, daemon=True).start()

    # ── Computed ─────────────────────────────────────────────────────────────

    @property
    def electrodes_without_contact(self) -> list[str]:
        return [c for c in self.channels if self.contact.get(c) is False]

    @property
    def is_signal_good(self) -> bool:
        return bool(self.channels) and all(self.contact.get(c) is True for c in self.channels)

    @property
    def is_connecting(self) -> bool:
        return self.connection["state"] == "connecting"

    # ── Actions (taps in the browser) ────────────────────────────────────────

    def choose_headset(self) -> None:
        """"Connect headset": show the list and keep scanning until one is picked."""
        with self.lock:
            self._stop_everything()
            self.is_demo = False
            self.connection = {"state": "disconnected"}
            self.found_headsets = []
            self.is_scan_slow = False
            self.screen = "choosingHeadset"
            self._scanning = True
            session = self._session
            self._headset_jobs.put(lambda: self._scan_job(session, time.monotonic()))

    def connect(self, name: str) -> None:
        with self.lock:
            if self.is_connecting or self.screen != "choosingHeadset":
                return
            self._session += 1                 # ends the scan loop
            self._scanning = False
            self.connection = {"state": "connecting", "name": name}
            session = self._session
            self._headset_jobs.put(lambda: self._connect_job(name, session))

    def cancel_choosing_headset(self) -> None:
        with self.lock:
            self._stop_everything()
            self.connection = {"state": "disconnected"}
            self.screen = "welcome"

    def start_demo(self) -> None:
        with self.lock:
            self._stop_everything()
            self.is_demo = True
            self.sim = SimulatedHeadset()
            self.device_name = "Demo"
            self.connection = {"state": "connected", "name": "Demo"}
            self._start_measuring(SimulatedHeadset.CHANNELS, SimulatedHeadset.CHANNELS, "demo")
            self.sim.start(self._chunk_callback(self._session))

    def restart_calibration(self) -> None:
        with self.lock:
            self.calibration = Calibration()
            self.tree = None
            self.is_paused = False
            self.screen = "calibration"
            self._marker("calibration restart")

    def start_calibration_recording(self) -> None:
        with self.lock:
            if self.calibration.is_waiting_for_tap:
                self.calibration.start_recording()
                self._marker(f"tap record {'eyes_open' if self.calibration.step == Step.EYES_OPEN else 'eyes_closed'}")

    def start_lighting(self) -> None:
        with self.lock:
            c = self.calibration
            if c.eyes_open_alpha is None or c.eyes_closed_alpha is None:
                return
            self.tree = ChristmasTree(c.eyes_open_alpha, c.eyes_closed_alpha)
            self.is_paused = False
            if self.sim:
                self.sim.eyes_closed = False
            self.screen = "lighting"
            self._marker(f"lighting start EO={c.eyes_open_alpha:.4f} EC={c.eyes_closed_alpha:.4f}")

    def play_again(self) -> None:
        self.start_lighting()

    def toggle_pause(self) -> None:
        with self.lock:
            self.is_paused = not self.is_paused
            self._marker("pause" if self.is_paused else "resume")

    def disconnect(self) -> None:
        with self.lock:
            self._stop_everything()
            self.connection = {"state": "disconnected"}
            self.screen = "welcome"

    def set_sim(self, eyes_closed: bool | None = None, o1_contact: bool | None = None) -> None:
        """Lab panel: play the person wearing the demo headset."""
        with self.lock:
            if not self.sim:
                return
            if eyes_closed is not None and eyes_closed != self.sim.eyes_closed:
                self.sim.eyes_closed = eyes_closed
                self._marker(f"demo eyes {'closed' if eyes_closed else 'open'}")
            if o1_contact is not None:
                self.sim.o1_contact = o1_contact

    def start_protocol(self) -> None:
        """Lab panel: start the guided recording (protocol.py). Needs a connected headset."""
        with self.lock:
            if self.recorder is None or self.protocol is not None:
                return
            self.protocol = Protocol(self.recorder.now)
            self._marker(f"protocol start {self.protocol.step.kind}")
            self._event("protocol", self.protocol.step.say)

    def stop_protocol(self) -> None:
        with self.lock:
            if self.protocol is not None:
                self.protocol = None
                self._marker("protocol stop")
                self._event("protocol", "Stopped.")

    def mark(self, text: str) -> None:
        """Lab panel: write your own note into markers.csv, e.g. "eyes closed now"."""
        with self.lock:
            self._marker(f"note {text}")

    def close(self) -> None:
        with self.lock:
            self._stop_everything()
        finished = threading.Event()
        self._headset_jobs.put(lambda: (self.headset.close(), finished.set()))
        finished.wait(timeout=10)

    # ── Headset (these run on the headset worker thread) ─────────────────────────

    def _headset_worker(self) -> None:
        while True:
            job = self._headset_jobs.get()
            try:
                job()
            except Exception as error:   # keep the worker alive whatever happens
                print(f"[headset] {type(error).__name__}: {error}")

    def _scan_job(self, session: int, started: float) -> None:
        with self.lock:
            if not self._scanning or session != self._session:
                return
        try:
            names = self.headset.scan()     # blocks ~1 second
        except Exception as error:
            with self.lock:
                if session == self._session:
                    self._fail(f"Could not look for Board's streams: {error}")
            return
        with self.lock:
            if not self._scanning or session != self._session:
                return
            self.found_headsets = names     # Board's current streams
            self.is_scan_slow = not self.found_headsets and time.monotonic() - started >= SLOW_SCAN_SECONDS
            self._headset_jobs.put(lambda: self._scan_job(session, started))   # scan again

    def _connect_job(self, name: str, session: int) -> None:
        try:
            self.headset.connect(name)
        except HeadsetError as error:
            with self.lock:
                if session == self._session:
                    self._fail(f"Could not connect to {name}: {error}")
            return

        with self.lock:
            cancelled = session != self._session
            if not cancelled:
                self.device_name = name
                self.connection = {"state": "connected", "name": model_from_name(name) or "Headset"}
                self._start_measuring(self.headset.alpha_channels(), self.headset.electrodes,
                                     self.headset.names_from)
                callback = self._chunk_callback(session)
        if cancelled:
            self.headset.disconnect()
            return

        self.headset.start_stream(callback, on_lost=lambda: self._headset_lost(session))

    def _headset_lost(self, session: int) -> None:
        # Called on the reader thread when Board's stream has had no samples for a while.
        with self.lock:
            if session == self._session and self.connection["state"] == "connected":
                self._fail("The headset stopped streaming. Is it still connected in Board?")

    # ── Measuring ────────────────────────────────────────────────────────────

    def _start_measuring(self, alpha_channels: list[str], electrodes: list[str], names_from: str) -> None:
        self.channels = alpha_channels
        self.electrodes = electrodes
        self.names_from = names_from
        self.contact = {}
        self.alpha_now = None
        self.meter = AlphaMeter(alpha_channels)
        self.history.clear()
        self.trace = np.zeros((0, len(electrodes)))
        self.recorder = Recorder(self.recordings_dir, self.device_name, electrodes, alpha_channels)
        self.recorder.marker(f"electrode names from {names_from}")
        self.restart_calibration()

    def _chunk_callback(self, session: int):
        def on_chunk(chunk: EegChunk) -> None:     # reader thread: hand over and return quickly
            self._chunks.put((session, chunk))
        return on_chunk

    def _process_chunks(self) -> None:
        while True:
            session, chunk = self._chunks.get()
            with self.lock:
                if session != self._session or self.meter is None:
                    continue
                try:
                    self._handle_chunk(chunk)
                except Exception:            # report it, keep processing
                    traceback.print_exc()

    def _handle_chunk(self, chunk: EegChunk) -> None:
        if self.recorder:
            self.recorder.chunk(chunk)
        for label, touching in zip(chunk.channels, chunk.contact):
            self.contact[label] = touching
        keep = int(TRACE_SECONDS * chunk.srate)
        self.trace_srate = chunk.srate
        self.trace = np.vstack([self.trace, chunk.samples])[-keep:] if self.trace.shape[1] == chunk.samples.shape[1] else chunk.samples

        if self.protocol is not None and self.recorder is not None:
            self._advance_protocol()

        alpha_ratio = self.meter.add(chunk)
        if alpha_ratio is not None:
            self.alpha_now = alpha_ratio
            self._handle(alpha_ratio, AlphaMeter.UPDATE_EVERY_SECONDS)

    def _handle(self, alpha_ratio: float, seconds: float) -> None:
        if self.screen == "calibration":
            # The simulated person follows the instructions: eyes closed while "Eyes closed" records.
            if self.sim and self.protocol is None:
                self.sim.eyes_closed = self.calibration.step == Step.EYES_CLOSED and self.calibration.is_recording
            if self.calibration.update(alpha_ratio, self.is_signal_good, seconds):
                c = self.calibration
                self._event("calibration", int(c.step))
                if c.step == Step.EYES_OPEN:
                    self._marker("calibration signal ok")
                elif c.step == Step.EYES_CLOSED:
                    self._marker(f"calibration eyes_open done EO={c.eyes_open_alpha:.4f}")
                else:
                    self._marker(f"calibration eyes_closed done EC={c.eyes_closed_alpha:.4f}")

        elif self.screen == "lighting" and self.tree and not self.is_paused and self.is_signal_good:
            # Readings with bad signal are skipped, as in calibration: the tree waits.
            lit = self.tree.update(alpha_ratio, seconds)
            if lit:
                self._event("star" if lit == "star" else "color", lit)
                self._marker(f"lit {lit} relaxation={self.tree.relaxation:.2f}")
            if lit == "star":
                self.screen = "won"

        tree = self.tree if self.screen in ("lighting", "won") else None
        relaxation = tree.relaxation if tree and tree.smoothed_alpha is not None else None
        self.history.append((self.recorder.now if self.recorder else 0.0, alpha_ratio, relaxation, self.screen))
        if self.recorder:
            self.recorder.alpha(self.screen, alpha_ratio, self.meter.channel_ratios,
                                tree.smoothed_alpha if tree else None, relaxation)

    def _advance_protocol(self) -> None:
        step = self.protocol.update(self.recorder.now)
        if step is True:
            self.protocol = None
            self._marker("protocol end")
            self._event("protocol", "All done. Thank you!")
        elif step is not None:
            self._marker(f"protocol {step.kind} {step.round}")
            self._event("protocol", step.say)
            if self.sim:   # the demo person follows the instructions too
                self.sim.eyes_closed = step.kind == "eyes_closed"
                self.sim.o1_contact = step.kind != "o1_off"

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _fail(self, message: str) -> None:
        self._stop_everything()
        self.connection = {"state": "failed", "message": message}
        self.screen = "welcome"

    def _stop_everything(self) -> None:
        self._session += 1
        self._scanning = False
        if self.sim:
            self.sim.stop()
            self.sim = None
        self._headset_jobs.put(self.headset.disconnect)
        if self.recorder:
            self.recorder.close()
            self.recorder = None
        self.meter = None
        self.tree = None
        self.protocol = None

    def _marker(self, text: str) -> None:
        if self.recorder:
            self.recorder.marker(text)

    def _event(self, kind: str, value) -> None:
        self.events.append({"id": self._next_event_id, "kind": kind, "value": value})
        self._next_event_id += 1

    # ── State for the browser ────────────────────────────────────────────────

    def state(self) -> dict:
        with self.lock:
            c, t = self.calibration, self.tree
            trace = {}
            rms = {}
            if len(self.trace) >= self.trace_srate:              # at least 1 s to filter
                centred = band_pass(self.trace, self.trace_srate)   # like Board's display
                for column, label in enumerate(self.electrodes):
                    if column < centred.shape[1]:
                        trace[label] = [round(v, 2) for v in centred[::2, column].tolist()]  # 125 points/s
                        rms[label] = round(float(np.sqrt(np.mean(centred[:, column] ** 2))), 1)
            return {
                "screen": self.screen,
                "connection": self.connection,
                "isDemo": self.is_demo,
                "deviceName": self.device_name,
                "isPaused": self.is_paused,
                "foundHeadsets": [{"name": n, "model": model_from_name(n)} for n in self.found_headsets],
                "isScanSlow": self.is_scan_slow,
                "isConnecting": self.is_connecting,
                "channels": self.channels,
                "electrodes": self.electrodes,
                "namesFrom": self.names_from,
                "contact": self.contact,
                "electrodesWithoutContact": self.electrodes_without_contact,
                "calibration": {
                    "step": int(c.step), "isRecording": c.is_recording, "secondsInStep": c.seconds_in_step,
                    "isWaitingForTap": c.is_waiting_for_tap,
                    "eyesOpenAlpha": c.eyes_open_alpha, "eyesClosedAlpha": c.eyes_closed_alpha,
                },
                "tree": None if t is None else {
                    "litColors": t.lit_colors, "starLit": t.star_lit, "relaxation": t.relaxation,
                    "smoothedAlpha": t.smoothed_alpha, "litBulbs": t.lit_bulbs,
                    "elapsedSeconds": t.elapsed_seconds,
                },
                "lab": {
                    "alphaNow": self.alpha_now,
                    "channelRatios": self.meter.channel_ratios if self.meter else {},
                    "rms": rms,
                    "trace": trace,
                    "history": [[round(h[0], 2), round(h[1], 4), None if h[2] is None else round(h[2], 3), h[3]]
                                for h in self.history],
                    "recording": str(self.recorder.folder) if self.recorder else None,
                    "protocol": None if self.protocol is None or self.recorder is None else {
                    "label": self.protocol.step.label,
                    "secondsLeft": round(self.protocol.seconds_left(self.recorder.now), 1),
                    "step": self.protocol.index + 1, "steps": len(self.protocol.steps),
                },
                "sim": None if not self.sim else {"eyesClosed": self.sim.eyes_closed, "o1Contact": self.sim.o1_contact},
                },
                "events": list(self.events),
                "settings": {
                    "signalCheckSeconds": Calibration.SIGNAL_CHECK_SECONDS,
                    "recordSeconds": Calibration.RECORD_SECONDS,
                    "colorLevels": ChristmasTree.COLOR_LEVELS, "starLevel": ChristmasTree.STAR_LEVEL,
                    "bulbCount": ChristmasTree.BULB_COUNT, "layout": ChristmasTree.LAYOUT,
                    "bulbColors": BULB_COLORS, "minimumAlphaRise": ChristmasTree.MINIMUM_ALPHA_RISE,
                },
            }
