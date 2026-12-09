import Foundation
import BrainAccessKit

/// Is each electrode really picking up EEG? Judged from the signal itself, on top of the
/// headset's own contact flag.
///
/// An electrode lifted off the skin does not always show up in the contact flag: with O1 pushed
/// off a HALO, the flag kept saying "in contact" while the signal was stuck at the amplifier's
/// limit, then showed only amplifier noise. That noise reads as an alpha ratio of about 0.19,
/// above a typical eyes-open level, so it would light the tree.
///
/// So every electrode is judged by the size (RMS) of its EEG over the last second. Only
/// 1–40 Hz counts, so neither the slow drift of dry electrodes nor 50/60 Hz mains hum does:
///
///   - above 200 µV: off the skin or moving (lifting O1 gave 1000–30000 µV)
///   - below 3 µV:   no EEG, only amplifier noise or a signal stuck at the limit
///
/// A good O1/O2 stayed between 3.5 and about 120 µV over 45 minutes, blinks and jaw clenching
/// included.
///
/// After a bad second, an electrode counts as good again only after 5 seconds within the limits:
/// the alpha meter looks at the last 4 s, so its numbers stay spoilt for a while, and a headset
/// that has just been put back keeps settling for a few seconds.
struct SignalCheck {

    static let rmsLimits = 3.0...200.0    // µV
    static let band = 1.0...40.0          // Hz
    static let windowSeconds = 1.0
    static let recoverySeconds = 5.0

    /// The channels to check, e.g. ["O1", "O2"].
    let channels: [String]

    /// The last `windowSeconds` of signal, one buffer per channel.
    private var buffers: [[Double]]

    /// Per channel: how many samples in a row the signal has been within the limits.
    private var goodSamples: [Int]

    init(channels: [String]) {
        self.channels = channels
        self.buffers = Array(repeating: [], count: channels.count)
        self.goodSamples = Array(repeating: 0, count: channels.count)
    }

    /// Adds a chunk of EEG. Returns, for every channel in `channels`, whether its signal has
    /// looked like EEG for the last `recoverySeconds`.
    mutating func add(_ chunk: EegChunk) -> [Bool] {
        let sampleRate = chunk.srate
        let windowLength = Int(Self.windowSeconds * Double(sampleRate))
        let recoveryLength = Int(Self.recoverySeconds * Double(sampleRate))

        var isGood = Array(repeating: false, count: channels.count)

        for (bufferIndex, label) in channels.enumerated() {
            guard let column = chunk.channels.firstIndex(of: label) else { continue }

            // 1. Copy the samples into the buffer and keep only the newest second.
            for row in 0..<chunk.sampleCount {
                let microvolts = chunk.samples[row * chunk.channels.count + column]
                buffers[bufferIndex].append(Double(microvolts))
            }
            let excess = buffers[bufferIndex].count - windowLength
            if excess > 0 {
                buffers[bufferIndex].removeFirst(excess)
            }

            // 2. Still filling the first second: nothing to judge yet.
            guard buffers[bufferIndex].count == windowLength else { continue }

            // 3. Count how long the signal has been within the limits.
            let rms = eegRMS(of: buffers[bufferIndex], sampleRate: sampleRate)
            if Self.rmsLimits.contains(rms) {
                goodSamples[bufferIndex] += chunk.sampleCount
            } else {
                goodSamples[bufferIndex] = 0
            }
            isGood[bufferIndex] = goodSamples[bufferIndex] >= recoveryLength
        }
        return isGood
    }

    // MARK: - EEG size

    /// RMS of the 1–40 Hz part of the signal, in µV.
    private func eegRMS(of signal: [Double], sampleRate: Int) -> Double {
        let flat = removeTrend(signal)
        let n = Double(flat.count)

        // Sum the power of every Fourier bin between 1 and 40 Hz (bins are 1 / window apart).
        // For a real signal, each bin's power appears twice (positive and negative frequency),
        // hence the 2; dividing by n² turns the sum into the mean square of that part of the signal.
        let step = Double(sampleRate) / n
        var power = 0.0
        for frequency in stride(from: Self.band.lowerBound, through: Self.band.upperBound, by: step) {
            var cosineSum = 0.0
            var sineSum = 0.0
            for (index, value) in flat.enumerated() {
                let phase = 2 * Double.pi * frequency * Double(index) / Double(sampleRate)
                cosineSum += value * cos(phase)
                sineSum += value * sin(phase)
            }
            power += cosineSum * cosineSum + sineSum * sineSum
        }
        return (2 * power).squareRoot() / n
    }

    /// Removes the best straight line through the signal (its offset and slow drift).
    private func removeTrend(_ signal: [Double]) -> [Double] {
        let n = Double(signal.count)
        let meanTime = (n - 1) / 2
        let meanValue = signal.reduce(0, +) / n

        var covariance = 0.0
        var variance = 0.0
        for (index, value) in signal.enumerated() {
            let time = Double(index) - meanTime
            covariance += time * (value - meanValue)
            variance += time * time
        }
        let slope = variance > 0 ? covariance / variance : 0

        return signal.enumerated().map { index, value in
            value - meanValue - slope * (Double(index) - meanTime)
        }
    }
}
