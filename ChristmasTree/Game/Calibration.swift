/// Learns this person's alpha level, in three steps:
///
///   1. Signal check – every electrode we use must give a good signal for 3 seconds in a row.
///                     Starts by itself as soon as the headset streams.
///   2. Eyes open    – 10 seconds of alpha with the eyes open  (the "not relaxed" level).
///   3. Eyes closed  – 10 seconds of alpha with the eyes closed (the "relaxed" level).
///                     Steps 2 and 3 wait until the player taps to start them.
///
/// Like `ChristmasTree`, it knows nothing about headsets: it receives an alpha ratio
/// four times a second, plus whether the electrodes are touching the skin.
struct Calibration {

    // MARK: - Settings

    static let signalCheckSeconds = 3.0
    static let recordSeconds = 10.0

    /// Readings from the start of each recording are skipped: the eyes are still opening or
    /// closing, and the meter's 4-second window still holds signal from before the tap.
    static let settleSeconds = 4.0

    // MARK: - State

    enum Step: Int {
        case signalCheck = 1
        case eyesOpen = 2
        case eyesClosed = 3
        case done = 4
    }

    private(set) var step = Step.signalCheck

    /// In the eyes-open and eyes-closed steps: `false` while waiting for the tap, `true` while recording.
    private(set) var isRecording = false

    /// Time spent in the current step (for the countdown ring).
    private(set) var secondsInStep = 0.0

    /// The results: average alpha ratio with eyes open and with eyes closed.
    private(set) var eyesOpenAlpha: Double?
    private(set) var eyesClosedAlpha: Double?

    private var readings: [Double] = []

    var isWaitingForTap: Bool {
        (step == .eyesOpen || step == .eyesClosed) && !isRecording
    }

    // MARK: - Actions

    /// The player tapped "Eyes open" or "Eyes closed".
    mutating func startRecording() {
        guard isWaitingForTap else { return }
        isRecording = true
        secondsInStep = 0
        readings = []
    }

    /// Call with every new alpha ratio. Returns `true` when a step has just finished.
    mutating func update(alphaRatio: Double, signalGood: Bool, seconds: Double) -> Bool {
        switch step {
        case .signalCheck:
            // The clock restarts whenever an electrode loses contact.
            secondsInStep = signalGood ? secondsInStep + seconds : 0
            guard secondsInStep >= Self.signalCheckSeconds else { return false }
            moveTo(.eyesOpen)
            return true

        case .eyesOpen, .eyesClosed:
            guard isRecording else { return false }   // Waiting for the tap.

            secondsInStep += seconds
            if secondsInStep > Self.settleSeconds && signalGood {
                readings.append(alphaRatio)
            }
            guard secondsInStep >= Self.recordSeconds else { return false }

            // No clean reading at all (electrodes kept losing contact)? Record this step again.
            guard !readings.isEmpty else {
                secondsInStep = 0
                return false
            }

            let average = readings.reduce(0, +) / Double(readings.count)
            if step == .eyesOpen {
                eyesOpenAlpha = average
                moveTo(.eyesClosed)
            } else {
                eyesClosedAlpha = average
                moveTo(.done)
            }
            return true

        case .done:
            return false
        }
    }

    private mutating func moveTo(_ next: Step) {
        step = next
        isRecording = false
        secondsInStep = 0
        readings = []
    }
}
