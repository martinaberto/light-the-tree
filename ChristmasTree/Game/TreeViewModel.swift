import Foundation
import Observation
import UIKit
import BrainAccessKit

/// Connects the pieces and publishes what the screens show:
///
///     Headset (or SimulatedHeadset) ─EegChunk─▶ AlphaMeter ─alpha ratio─▶ Calibration, then ChristmasTree
///                                       └─────▶ SignalCheck ─good signal?─┘ (bad = readings skipped)
///
/// Screens: welcome ─connect─▶ choosingHeadset ─tap one─▶ calibration ─start lighting─▶ lighting ─star lit─▶ won
@Observable
@MainActor
final class TreeViewModel {

    enum Screen {
        case welcome
        case choosingHeadset
        case calibration
        case lighting
        case won
    }

    enum Connection: Equatable {
        case disconnected
        case connecting(name: String)
        case connected(name: String)
        case failed(message: String)
    }

    private(set) var screen = Screen.welcome
    private(set) var connection = Connection.disconnected
    private(set) var calibration = Calibration()
    private(set) var tree: ChristmasTree?
    private(set) var isPaused = false

    /// Headsets found by the scan, in the order they were found.
    private(set) var foundHeadsets: [DiscoveredDevice] = []

    /// No headset found for a while: the picker shows tips.
    private(set) var isScanSlow = false

    /// The electrodes being measured, e.g. ["O1", "O2"], and whether each gives a good signal:
    /// the headset reports contact and `SignalCheck` finds EEG-sized signal.
    private(set) var channels: [String] = []
    private(set) var contact: [String: Bool] = [:]

    /// Demo mode: a pretend headset with an "eyes closed" switch.
    let simulator = SimulatedHeadset()
    private(set) var isDemo = false

    private let headset = Headset()
    private let feedback = Feedback()
    private var runTask: Task<Void, Never>?
    private var scanTask: Task<Void, Never>?
    private var slowScanTask: Task<Void, Never>?

    // MARK: - Derived values for the screens

    /// Electrodes without a good signal (not touching the skin, moving, or recovering).
    var electrodesWithoutContact: [String] {
        channels.filter { contact[$0] == false }
    }

    /// Every measured electrode gives a good signal. While not, calibration and lighting
    /// skip the readings.
    var isSignalGood: Bool {
        !channels.isEmpty && channels.allSatisfy { contact[$0] == true }
    }

    var isConnecting: Bool {
        if case .connecting = connection { return true }
        return false
    }

    var deviceName: String {
        if case .connected(let name) = connection { return name }
        return ""
    }

    // MARK: - Actions

    /// "Connect headset": open the list and scan until the user picks a headset.
    func chooseHeadset() {
        isDemo = false
        connection = .disconnected
        foundHeadsets = []
        isScanSlow = false
        screen = .choosingHeadset

        scanTask?.cancel()
        scanTask = Task {
            for await device in headset.scan() {
                remember(device)
            }
        }

        slowScanTask?.cancel()
        slowScanTask = Task {
            try? await Task.sleep(nanoseconds: 15_000_000_000)
            if !Task.isCancelled { isScanSlow = true }
        }
    }

    /// The user tapped a headset in the list.
    func connect(to device: DiscoveredDevice) {
        stopScanning()
        start { try await self.runWithHeadset(device) }
    }

    func cancelChoosingHeadset() {
        stopScanning()
        screen = .welcome
    }

    func startDemo() {
        isDemo = true
        start {
            self.connection = .connected(name: "Demo")
            try await self.measure(self.simulator.stream(), channels: SimulatedHeadset.channels)
        }
    }

    func restartCalibration() {
        calibration = Calibration()
        tree = nil
        isPaused = false
        screen = .calibration
    }

    /// The player tapped "Eyes open, 10 s" or "Eyes closed, 10 s".
    func startCalibrationRecording() {
        calibration.startRecording()
    }

    func startLighting() {
        guard let eyesOpen = calibration.eyesOpenAlpha,
              let eyesClosed = calibration.eyesClosedAlpha else { return }
        tree = ChristmasTree(eyesOpenAlpha: eyesOpen, eyesClosedAlpha: eyesClosed)
        isPaused = false
        if isDemo { simulator.eyesClosed = false }
        screen = .lighting
    }

    func playAgain() {
        startLighting()   // Same calibration, fresh tree.
    }

    func togglePause() {
        isPaused.toggle()
    }

    func disconnect() {
        stopScanning()
        runTask?.cancel()
        runTask = nil
        if !isDemo {
            Task { await headset.disconnect() }
        }
        connection = .disconnected
        screen = .welcome
        UIApplication.shared.isIdleTimerDisabled = false
    }

    // MARK: - The run

    private func runWithHeadset(_ device: DiscoveredDevice) async throws {
        connection = .connecting(name: device.name)
        let session = try await headset.connect(to: device)

        connection = .connected(name: device.model.rawValue.uppercased())
        let channels = Headset.alphaChannels(of: session)
        try await measure(headset.stream(from: session), channels: channels)
    }

    /// The main loop: every chunk goes into the meter; every new alpha ratio goes into the game.
    private func measure(_ chunks: AsyncThrowingStream<EegChunk, Error>, channels: [String]) async throws {
        self.channels = channels
        var meter = AlphaMeter(channels: channels)
        var signalCheck = SignalCheck(channels: channels)
        restartCalibration()

        // Keep the screen on: with the eyes closed nobody touches the phone.
        UIApplication.shared.isIdleTimerDisabled = true

        for try await chunk in chunks {
            updateContact(from: chunk, signalLooksGood: signalCheck.add(chunk))

            if let alphaRatio = meter.add(chunk) {
                handle(alphaRatio: alphaRatio, seconds: AlphaMeter.updateEverySeconds)
            }
        }
    }

    private func handle(alphaRatio: Double, seconds: Double) {
        switch screen {
        case .calibration:
            // In demo mode the pretend headset follows the calibration instructions by itself.
            if isDemo { simulator.eyesClosed = calibration.step == .eyesClosed && calibration.isRecording }

            if calibration.update(alphaRatio: alphaRatio, signalGood: isSignalGood, seconds: seconds) {
                feedback.calibrationStepFinished(next: calibration.step)
            }

        case .lighting:
            // While an electrode is bad the tree waits: noise must not light it.
            guard !isPaused, isSignalGood, var tree else { return }
            let event = tree.update(alphaRatio: alphaRatio, seconds: seconds)
            self.tree = tree

            switch event {
            case .colorLit(let color):
                feedback.colorLit(color)
            case .starLit:
                feedback.starLit()
                screen = .won
            case nil:
                break
            }

        case .welcome, .choosingHeadset, .won:
            break
        }
    }

    private func remember(_ device: DiscoveredDevice) {
        if let index = foundHeadsets.firstIndex(where: { $0.id == device.id }) {
            foundHeadsets[index] = device   // Seen again: keep its place, update the signal strength.
        } else {
            foundHeadsets.append(device)
        }
    }

    private func stopScanning() {
        scanTask?.cancel()
        scanTask = nil
        slowScanTask?.cancel()
        slowScanTask = nil
    }

    /// Good = the headset reports contact AND the signal check finds EEG.
    /// `signalLooksGood` is in the order of `channels`.
    private func updateContact(from chunk: EegChunk, signalLooksGood: [Bool]) {
        for (channelIndex, label) in channels.enumerated() {
            var headsetContact = true
            if let index = chunk.channels.firstIndex(of: label), index < chunk.contact.count {
                headsetContact = chunk.contact[index]
            }
            contact[label] = headsetContact && signalLooksGood[channelIndex]
        }
    }

    private func start(_ run: @escaping () async throws -> Void) {
        runTask?.cancel()
        contact = [:]
        runTask = Task {
            do {
                try await run()
                // The stream only ends on its own if the headset went away.
                if !Task.isCancelled {
                    fail("The headset stopped streaming.")
                }
            } catch {
                // Errors after the user disconnected are expected; ignore them.
                if !Task.isCancelled {
                    fail(error.localizedDescription)
                }
            }
        }
    }

    private func fail(_ message: String) {
        connection = .failed(message: message)
        screen = .welcome
        UIApplication.shared.isIdleTimerDisabled = false
    }
}
