# Light the Tree 🎄

A Christmas tree you light up with your brain. Put on a BrainAccess EEG headset, close your eyes
and relax: as your alpha waves rise, the lights come on one colour at a time, and when you stay
calm long enough the star lights up.

![The app: calibration, the empty tree, the tree lighting up, and the win screen](docs/screens.png)

A small iPhone app (SwiftUI) built on the **BrainAccessKit** iOS SDK, made to be read, changed and
forked. How it was built: [the blog post](https://www.brainaccess.ai/light-up-a-christmas-tree-with-your-brain-how-to-build-an-iphone-bci-app-with-claude-code-and-our-mobile-sdk/).

- **Try a demo with real EEG data** in your browser: [brainaccess.ai/light-the-tree-preview](https://www.brainaccess.ai/light-the-tree-preview)
- **Try it on your PC** with the Python version: [start here](test-bench/README.md)

> **The BrainAccess mobile SDK** (which includes BrainAccessKit for iOS) is not part of this
> repository. **Until January 6** anyone can download it for free from
> [brainaccess.ai/download](https://www.brainaccess.ai/download) (`BrainAccessKit-iOS.zip`).
> After that it stays free for BrainAccess customers: request access at
> [brainaccess@neurotechnology.com](mailto:brainaccess@neurotechnology.com).

## Run it on your iPhone

You need:

- a Mac with **Xcode 15 or later** (free from the Mac App Store)
- an iPhone with **iOS 17 or later**, and its cable
- an **Apple ID**
- the **BrainAccessKit SDK** 1.0.0 (see above)
- a BrainAccess headset (HALO, MINI, MIDI, MAXI or EXG8). Without one, use **Try demo** or see the browser preview.

### 1. Build

1. Download this repository (**Code → Download ZIP**, or `git clone`).
2. Unzip `BrainAccessKit-iOS.zip` and put the `BrainAccessKit-1.0.0` folder it contains into the
   repository folder, so it looks like this (the folder name must be exactly `BrainAccessKit-1.0.0`):

   ```
   ChristmasTree.xcodeproj
   ChristmasTree/
   BrainAccessKit-1.0.0/
   ```

3. Open `ChristmasTree.xcodeproj` and wait until Xcode has loaded the package.
4. In **Xcode → Settings → Accounts**, click **+** and sign in with your Apple ID.
5. Click the **ChristmasTree** project, then the **ChristmasTree** target, then
   **Signing & Capabilities**:
   - **Team**: your name *(Personal Team)*.
   - **Bundle Identifier**: change it to your own, e.g. `com.yourname.lightthetree`.

No iPhone at hand? Choose an iPhone simulator at the top of the window and press **▶**. The
Simulator has no Bluetooth, so use **Try demo**.

### 2. Install on your iPhone

1. Connect the iPhone with the cable, unlock it and tap **Trust**.
2. On the iPhone: **Settings → Privacy & Security → Developer Mode** → on. The phone restarts.
   (If it is not there, choose the phone in Xcode first, then look again.)
3. In Xcode, choose your iPhone at the top of the window and press **▶**.
4. The first time, the app won't open: on the iPhone go to **Settings → General → VPN & Device
   Management**, tap your Apple ID and **Trust**. Then open the app.
5. Allow **Bluetooth** when asked.

With a free Apple ID the app stops opening after **7 days**: connect the iPhone and press **▶**
again to renew it.

### 3. Play

1. Switch on the headset, tap **Connect headset** and pick yours (its name ends with the number
   printed on it, e.g. "BA HALO 108").
2. **Calibrate**: the app checks the electrodes, then records 10 s with eyes open and 10 s with
   eyes closed.
3. **Start lighting**, close your eyes and relax.

### Share it with others (TestFlight)

To put the app on other people's iPhones, without the 7-day limit, you need the paid
[Apple Developer Program](https://developer.apple.com/programs/) (99 USD a year):

1. Enroll, then choose your new team under **Signing & Capabilities**.
2. In [App Store Connect](https://appstoreconnect.apple.com), create a **New App** with your
   Bundle Identifier.
3. In Xcode choose **Any iOS Device**, then **Product → Archive → Distribute App → App Store
   Connect**.
4. In App Store Connect, under **TestFlight**, invite testers: up to 100 team members without
   review, or up to 10,000 people by email or public link after a short review by Apple.

Testers install the app with Apple's **TestFlight** app. Each build works for 90 days.

## How it works

Alpha waves (8–12 Hz) at the back of the head get stronger when you close your eyes and relax.

```
Headset ──EEG──▶ AlphaMeter ──alpha ratio, 4× per second──▶ Calibration, then ChristmasTree ──▶ screens
         └────▶ SignalCheck ──good signal? (if not, readings are skipped)──┘
```

- **AlphaMeter**: four times a second, on the last 4 s of EEG from the electrodes at the back of
  the head (O1, O2 and any of Oz, POz, PO3/4, PO7/8, Pz, P3/4 the headset has):
  `alpha ratio = power(8–12 Hz) / power(4–30 Hz)`.
- **SignalCheck**: an electrode is bad when its signal over the last second is above 200 µV
  (off the skin or moving) or below 3 µV (no EEG). Bad readings are skipped.
- **Calibration**: your alpha with eyes open and eyes closed. While playing, the *calm score* is
  0 at your eyes-open level and 1 at your eyes-closed level.
- **ChristmasTree**: hold the calm score above 0.2, 0.4, 0.6 and 0.8 for 2 s to light red,
  teal, purple and yellow; then 0.9 for 4 s lights the star. Change these at the top of
  `ChristmasTree.swift`.

## The code

```
ChristmasTree/
├── BrainAccess/                ← start here to learn the SDK
│   ├── Headset.swift           ← every SDK call: scan, connect, choose channels, stream
│   ├── AlphaMeter.swift        ← EEG → alpha ratio
│   ├── SignalCheck.swift       ← is each electrode giving real EEG?
│   └── SimulatedHeadset.swift  ← fake EEG for Try demo and the Simulator
├── Game/
│   ├── Calibration.swift       ← signal check, eyes-open and eyes-closed levels
│   ├── ChristmasTree.swift     ← game rules: colours, star
│   ├── Feedback.swift          ← chimes and vibration
│   └── TreeViewModel.swift     ← connects the pieces and drives the screens
├── Views/                      ← SwiftUI screens
├── Assets.xcassets/            ← the BrainAccess logo
└── App/ChristmasTreeApp.swift
test-bench/                     ← the Python version
```

Using the SDK (`Headset.swift`):

```swift
import BrainAccessKit

let client = BrainAccessClient(transport: CoreBluetoothTransport())

for await device in client.scan() { /* list it; the user taps one */ }   // 1. scan
let session = try await client.connect(pickedDevice).get()                 // 2. connect
let config = session.currentConfig()                                       // 3. channels

for try await chunk in session.stream() {                                  // 4. stream
    // chunk.channels  ["Fp1", "Fp2", "O1", "O2"]
    // chunk.samples   µV: samples[row * channels.count + column]
    // chunk.contact   per channel: touching the skin?
}
```

The Python files in `test-bench/christmas/` mirror the Swift files line by line, so you can try a change on your PC first, then copy it to Swift.

## License

This app, the test bench included, is under the MIT License ([`LICENSE`](LICENSE)). The
BrainAccessKit SDK is proprietary and covered by the `LICENSE.md` in its own folder.
