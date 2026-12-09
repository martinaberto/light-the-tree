"""The headset, through BrainAccess Board (the iOS app talks to the headset itself; see Headset.swift).

Board connects the headset and publishes its EEG as an LSL stream. Its header carries everything
the game needs, so this file has no BrainAccess SDK in it:

  1. Scan     - list the headsets Board is streaming, e.g. "BA HALO 108".
  2. Connect  - open that stream and read its electrode names (Board's names, as Board shows them).
  3. Channels - choose the electrodes over the back of the head.
  4. Stream   - EEG chunks with skin contact, delivered on a reader thread.

Board's stream (its "LSL contract v1"): name "<headset>_<MODEL>_BrainAccess", type "EEG",
source_id = the headset's name. Columns: the electrodes (type EEG, microvolts), then
contact_<electrode> (1 = touching the skin), then extra columns the game ignores.

Board's contact column did not notice O1 lifted off the skin, so an electrode also counts as
"no contact" when its signal is too big or flat (signal_check.py).
"""

import socket
import threading
from typing import Callable

import numpy as np
import pylsl

from .eeg_chunk import EegChunk
from .signal_check import SignalCheck

# Electrodes over the back of the head, where alpha is strongest (same list as Headset.swift).
ALPHA_ELECTRODES = ["O1", "O2", "Oz", "PO3", "PO4", "POz", "PO7", "PO8", "P3", "P4", "Pz"]

BOARD_SUFFIX = "_BrainAccess"
SCAN_SECONDS = 1.0         # How long one scan listens for streams.
NO_DATA_SECONDS = 3.0      # The stream counts as lost after this long without samples.


class HeadsetError(Exception):
    pass


class Headset:
    def __init__(self):
        self._streams: dict[str, pylsl.StreamInfo] = {}   # last scan, by headset name
        self._inlet: pylsl.StreamInlet | None = None
        self._reader: threading.Thread | None = None
        self._stop = threading.Event()
        self.model = ""
        self.electrodes: list[str] = []      # electrode names, in the stream's order
        self.names_from = ""                 # Board's template the names came from
        self.sample_rate = 0
        self._eeg_columns: list[int] = []
        self._contact_columns: list[int | None] = []

    # ── 1. Scan ──────────────────────────────────────────────────────────────

    def scan(self) -> list[str]:
        """Names of the headsets Board is streaming, e.g. ["BA HALO 108"]. Takes about 1 second.
        A headset shows up once it is connected in Board with LSL on. Streams from Board on other
        computers on the network show up too, with the computer's name after the headset's."""
        this_computer = socket.gethostname().lower()
        found = {}
        # resolve_streams listens for the whole time (resolve_byprop would stop at the first one).
        for info in pylsl.resolve_streams(wait_time=SCAN_SECONDS):
            if info.type() != "EEG" or not info.name().endswith(BOARD_SUFFIX):
                continue                     # not EEG from Board
            name = info.source_id()
            if info.hostname().lower() != this_computer:
                name = f"{name} @ {info.hostname()}"
            found[name] = info
        self._streams = found
        return sorted(found)

    # ── 2. Connect ───────────────────────────────────────────────────────────

    def connect(self, name: str) -> None:
        """Opens the stream of the headset with this name (from the last scan) and reads its
        electrode names. Raises HeadsetError if it is gone."""
        info = self._streams.get(name)
        if info is None:
            raise HeadsetError(f"{name} is no longer streaming in Board.")
        try:
            inlet = pylsl.StreamInlet(info, max_buflen=10, processing_flags=pylsl.proc_clocksync)
            full = inlet.info(timeout=5.0)      # the header, with the channel descriptions
        except Exception as error:
            raise HeadsetError(f"Could not open the stream of {name}: {error}") from error

        labels, types = [], []
        channel = full.desc().child("channels").child("channel")
        while not channel.empty():
            labels.append(channel.child_value("label"))
            types.append(channel.child_value("type").upper())
            channel = channel.next_sibling()
        if len(labels) != full.channel_count():
            raise HeadsetError(f"The stream of {name} has no channel names.")

        self._eeg_columns = [i for i, t in enumerate(types) if t == "EEG"]
        if not self._eeg_columns:
            raise HeadsetError(f"The stream of {name} has no EEG channels.")
        self.electrodes = [labels[i] for i in self._eeg_columns]
        contact = {label: i for i, label in enumerate(labels) if label.startswith("contact_")}
        self._contact_columns = [contact.get(f"contact_{e}") for e in self.electrodes]
        self.sample_rate = round(full.nominal_srate())
        self.model = full.desc().child_value("model") or model_from_name(name)
        template = full.desc().child("brainaccess").child_value("template_name")
        self.names_from = f"Board, template {template}" if template else "Board"
        self._inlet = inlet

    # ── 3. Channels ──────────────────────────────────────────────────────────

    def alpha_channels(self) -> list[str]:
        """The electrodes to measure alpha on: whichever of ALPHA_ELECTRODES this headset has
        (HALO: O1 O2; MIDI: P3 Pz P4 O1 Oz O2; ...), or every electrode if it has none of them."""
        chosen = [name for name in self.electrodes if name in ALPHA_ELECTRODES]
        return chosen or list(self.electrodes)

    # ── 4. Stream ────────────────────────────────────────────────────────────

    def start_stream(self, on_chunk: Callable[[EegChunk], None], on_lost: Callable[[], None]) -> None:
        """Reads the stream on a thread. `on_chunk` gets an EegChunk of all electrodes whenever
        samples arrive; `on_lost` is called once if no samples come for NO_DATA_SECONDS
        (headset off, disconnected in Board, or Board closed)."""
        inlet, stop = self._inlet, threading.Event()
        self._stop = stop
        eeg, contact_columns = self._eeg_columns, self._contact_columns
        electrodes, srate = list(self.electrodes), self.sample_rate
        signal_check = SignalCheck(srate)

        def read() -> None:
            try:
                inlet.open_stream(timeout=5.0)
            except Exception:
                on_lost()
                return
            last_data = pylsl.local_clock()
            while not stop.is_set():
                data, _ = inlet.pull_chunk(timeout=0.1, max_samples=max(srate, 1))
                if not data:
                    if pylsl.local_clock() - last_data > NO_DATA_SECONDS:
                        if not stop.is_set():
                            on_lost()
                        return
                    continue
                last_data = pylsl.local_clock()
                block = np.asarray(data, dtype=float)
                samples = block[:, eeg]
                looks_like_eeg = signal_check.add(samples)
                contact = [ok and (column is None or bool(np.all(block[:, column] > 0.5)))
                           for column, ok in zip(contact_columns, looks_like_eeg)]
                on_chunk(EegChunk(channels=electrodes, samples=samples, contact=contact, srate=srate))

        self._reader = threading.Thread(target=read, name="board-stream", daemon=True)
        self._reader.start()

    def disconnect(self) -> None:
        """Stops reading. The headset stays connected in Board. Safe to call more than once."""
        self._stop.set()
        reader, self._reader = self._reader, None
        if reader is not None and reader is not threading.current_thread():
            reader.join(timeout=2.0)
        inlet, self._inlet = self._inlet, None
        if inlet is not None:
            try:
                inlet.close_stream()
            except Exception:
                pass

    def close(self) -> None:
        """Call once when the program ends."""
        self.disconnect()


def model_from_name(name: str) -> str:
    """"BA HALO 108" -> "HALO"."""
    parts = name.split()
    return parts[1] if len(parts) >= 3 else ""
