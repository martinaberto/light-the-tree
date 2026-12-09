import BrainAccessKit

/// Every call this app makes to the BrainAccess SDK is in this file, in four steps:
///
///   1. Scan      – list the headsets that are switched on nearby, so the user can pick theirs
///   2. Connect   – open a session with it
///   3. Channels  – choose the electrodes at the back of the head, where alpha waves are strongest
///   4. Stream    – receive EEG as a sequence of small chunks (`EegChunk`)
///
/// The rest of the app (the algorithm, the tree, the UI) only ever sees `EegChunk`s.
@MainActor
final class Headset {

    /// The SDK entry point. `CoreBluetoothTransport` talks to the headset over the phone's Bluetooth.
    /// Created on first use: that is when iOS asks the user for Bluetooth permission.
    private lazy var client = BrainAccessClient(transport: CoreBluetoothTransport())

    // MARK: - Step 1: Scan

    /// Headsets nearby, reported as they are found:
    ///   - `device.name`  – e.g. "BA HALO 108"; the number is printed on the headset, so people
    ///                      can tell theirs apart when several are switched on
    ///   - `device.model` – .halo, .mini, .midi, .maxi or .exg8
    ///   - `device.rssi`  – signal strength in dBm: about -40 right next to the phone, -90 far away
    ///
    /// The same headset can be reported more than once. Scanning runs until the loop over this
    /// stream ends or its task is cancelled. A headset connected to another phone does not show up.
    func scan() -> AsyncStream<DiscoveredDevice> {
        client.scan()
    }

    // MARK: - Step 2: Connect

    /// Connects to the headset. When this returns, the session is ready to stream.
    func connect(to device: DiscoveredDevice) async throws -> DeviceSession {
        // `connect` returns a `Result`; `.get()` turns a failure into a thrown error.
        try await client.connect(device).get()
    }

    // MARK: - Step 3: Choose channels

    /// Electrodes over the occipital and parietal areas (back of the head), where alpha rises
    /// when the eyes close. Every BrainAccess headset has at least O1 and O2; the bigger caps
    /// (MINI, MIDI, MAXI) also have some of the others, which makes the measurement more stable.
    static let alphaElectrodes = ["O1", "O2", "Oz", "PO3", "PO4", "POz", "PO7", "PO8", "P3", "P4", "Pz"]

    /// The alpha electrodes this particular headset is streaming.
    static func alphaChannels(of session: DeviceSession) -> [String] {
        // The configuration lists every channel of the headset and whether it is active.
        let config = session.currentConfig()
        var activeChannels: [String] = []
        for (label, isActive) in zip(config.channels, config.active) where isActive {
            activeChannels.append(label)
        }

        let chosen = alphaElectrodes.filter { activeChannels.contains($0) }

        // Fallback for a headset with custom electrode labels: use every active channel.
        return chosen.isEmpty ? activeChannels : chosen
    }

    // MARK: - Step 4: Stream

    /// EEG chunks from the headset. The headset starts streaming when you start iterating
    /// (`for try await chunk in ...`) and stops when the loop ends or its task is cancelled.
    ///
    /// Each chunk holds a few samples of every active channel, in microvolts:
    ///   - `chunk.channels`    – channel labels, e.g. ["Fp1", "Fp2", "O1", "O2"]
    ///   - `chunk.samples`     – flat array, one row per sample: `samples[row * channels.count + column]`
    ///   - `chunk.sampleCount` – number of rows
    ///   - `chunk.srate`       – samples per second (250 by default)
    ///   - `chunk.contact`     – per channel: is the electrode touching the skin?
    func stream(from session: DeviceSession) -> AsyncThrowingStream<EegChunk, Error> {
        session.stream()
    }

    // MARK: - Done

    func disconnect() async {
        await client.disconnectAll()
    }
}
