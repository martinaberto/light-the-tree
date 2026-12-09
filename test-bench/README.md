# Light the Tree – Python version

The **Light the Tree** app on your computer. It runs the same algorithm as the iPhone app, shows
the same screens in your browser, and adds a lab panel with the numbers behind them. It works on
Windows, macOS and Linux, with a real BrainAccess headset or with a simulated one.

## Start

1. Download this repository (**Code → Download ZIP**, or `git clone`).
2. Install [pixi](https://pixi.sh), which sets up Python and the libraries in their own folder.
   In a terminal (Windows: **PowerShell**; macOS: **Terminal**):

   ```
   # Windows
   powershell -ExecutionPolicy ByPass -c "irm -useb https://pixi.sh/install.ps1 | iex"
   # macOS / Linux
   curl -fsSL https://pixi.sh/install.sh | sh
   ```

   Then open a new terminal.
3. Go to this folder and start it:

   ```
   cd test-bench
   pixi run start
   ```

   The first time takes a few minutes. Then the app opens in your browser. **Ctrl+C** stops it.

**No headset?** Click **Try demo**. A simulated person follows the calibration by themselves;
while lighting, close their eyes in the **Demo person** box (or press space).

**With a headset:** the test bench reads it through **BrainAccess Board**.

1. Install Board from [brainaccess.ai/download](https://www.brainaccess.ai/download).
2. Switch on the headset, connect it in Board and check that the signal looks calm (move hair
   aside under O1 and O2, at the back of the head).
3. Leave Board open, click **Connect headset** here and pick yours. Then calibrate and play.

Board connects and disconnects the headset; the test bench only reads its stream. If the stream
stops for 3 seconds, the app goes back to the start screen and says why.

## What you see

Next to the app's screens, a lab panel shows what the algorithm sees: the alpha ratio over the
last 60 s with your calibration levels, each electrode's contact, signal size and alpha, and the
raw EEG. **Guided recording** (a voice leads you through eyes open / eyes closed rounds) and
**Marker** (a note saved in the recording) help you test your own headset.

## Recordings

Every session is saved in `recordings/` (kept out of git): the EEG, your taps and notes, and the
alpha the game used.

```
pixi run analyze    # replays your newest recording: scores per electrode, the game replayed, a plot
pixi run test       # checks the algorithm on known signals
```

Change a setting in `christmas/*.py`, run `pixi run analyze` again on the same recording, and
compare.

## The code

```
app.py                       start: web server + browser
christmas/
├── headset.py               reads Board's stream (LSL)
├── alpha_meter.py           EEG -> alpha ratio                 = AlphaMeter.swift
├── signal_check.py          is each electrode giving EEG?      = SignalCheck.swift
├── calibration.py           signal check, EO and EC            = Calibration.swift
├── christmas_tree.py        game rules                         = ChristmasTree.swift
├── simulated_headset.py     fake EEG for Try demo              = SimulatedHeadset.swift
├── game.py                  drives the screens                 = TreeViewModel.swift
└── ...                      recorder, server, EEG chunk
web/index.html               the screens and the lab panel
tools/analyze.py             replay and plot a recording
```

The files marked `=` follow the Swift files line by line, so a change you try here is easy to copy
to the iPhone app.
