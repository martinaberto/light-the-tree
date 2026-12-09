import Foundation
import BrainAccessKit

/// Turns raw EEG into a single number: how strong the alpha waves are.
///
///     alpha ratio = power between 8 and 12 Hz  /  power between 4 and 30 Hz
///
/// Alpha waves (8–12 Hz) grow when you close your eyes and relax. Dividing by the total power
/// gives a ratio between 0 and 1 that does not depend on the headset, the gain or how well the
/// electrodes touch the skin, so it compares well between people and devices.
///
/// The meter keeps the last 4 seconds of every chosen channel and computes a new ratio every
/// 0.25 seconds, averaged over the channels. Alpha comes and goes in bursts even with closed eyes,
/// and a single short window measures it roughly: on real HALO recordings 4 s separated eyes open
/// from closed clearly better than 2 s and halved the jitter of the calm bar, at the cost of
/// reacting about a second later.
struct AlphaMeter {

    static let alphaBand = 8.0...12.0     // Hz
    static let totalBand = 4.0...30.0     // Hz; below 4 Hz is mostly movement and sweat
    static let windowSeconds = 4.0        // How much signal each estimate looks at
    static let updateEverySeconds = 0.25  // How often a new estimate comes out

    /// The channels this meter listens to, e.g. ["O1", "O2"].
    let channels: [String]

    /// The last `windowSeconds` of signal, one buffer per channel.
    private var buffers: [[Double]]
    private var sampleRate = 250
    private var samplesSinceLastEstimate = 0

    init(channels: [String]) {
        self.channels = channels
        self.buffers = Array(repeating: [], count: channels.count)
    }

    /// Adds a chunk of EEG. Returns a new alpha ratio every `updateEverySeconds`, otherwise `nil`.
    mutating func add(_ chunk: EegChunk) -> Double? {
        sampleRate = chunk.srate
        let windowLength = Int(Self.windowSeconds * Double(sampleRate))

        // 1. Copy the samples of our channels into their buffers.
        for (bufferIndex, label) in channels.enumerated() {
            guard let column = chunk.channels.firstIndex(of: label) else { continue }

            for row in 0..<chunk.sampleCount {
                let microvolts = chunk.samples[row * chunk.channels.count + column]
                buffers[bufferIndex].append(Double(microvolts))
            }

            // Keep only the newest `windowLength` samples.
            let excess = buffers[bufferIndex].count - windowLength
            if excess > 0 {
                buffers[bufferIndex].removeFirst(excess)
            }
        }

        // 2. Is it time for a new estimate?
        // Subtract rather than reset to 0, so the leftover samples count towards the next estimate
        // and estimates come every 0.25 s on average, whatever the chunk size.
        let updateEvery = Int(Self.updateEverySeconds * Double(sampleRate))
        samplesSinceLastEstimate += chunk.sampleCount
        guard samplesSinceLastEstimate >= updateEvery else {
            return nil
        }
        samplesSinceLastEstimate -= updateEvery

        // 3. Alpha ratio of every full buffer, averaged.
        let fullBuffers = buffers.filter { $0.count == windowLength }
        guard !fullBuffers.isEmpty else { return nil }   // Still filling the first 4 seconds.

        let ratios = fullBuffers.map { alphaRatio(of: $0) }
        return ratios.reduce(0, +) / Double(ratios.count)
    }

    // MARK: - Band power

    private func alphaRatio(of signal: [Double]) -> Double {
        let prepared = removeMeanAndTaper(signal)

        // Frequency resolution of a 4-second window is 1 / 4 s = 0.25 Hz.
        let step = 1.0 / Self.windowSeconds

        var alphaPower = 0.0
        var totalPower = 0.0
        for frequency in stride(from: Self.totalBand.lowerBound, through: Self.totalBand.upperBound, by: step) {
            let power = power(at: frequency, in: prepared)
            totalPower += power
            if Self.alphaBand.contains(frequency) {
                alphaPower += power
            }
        }
        return totalPower > 0 ? alphaPower / totalPower : 0
    }

    /// How much of one frequency the signal contains: correlate it with a cosine and a sine of
    /// that frequency (this is a single bin of a Fourier transform).
    private func power(at frequency: Double, in signal: [Double]) -> Double {
        var cosineSum = 0.0
        var sineSum = 0.0
        for (n, value) in signal.enumerated() {
            let phase = 2 * Double.pi * frequency * Double(n) / Double(sampleRate)
            cosineSum += value * cos(phase)
            sineSum += value * sin(phase)
        }
        return cosineSum * cosineSum + sineSum * sineSum
    }

    /// Removes the DC offset and fades the window in and out (Hann window), so the cut edges of
    /// the 4-second window do not leak power into every frequency.
    private func removeMeanAndTaper(_ signal: [Double]) -> [Double] {
        let mean = signal.reduce(0, +) / Double(signal.count)
        let last = Double(signal.count - 1)
        return signal.enumerated().map { n, value in
            let hann = 0.5 - 0.5 * cos(2 * Double.pi * Double(n) / last)
            return (value - mean) * hann
        }
    }
}
