import Foundation
import Observation
import BrainAccessKit

/// A pretend headset that produces EEG-like chunks, so the app runs without hardware:
/// in the iOS Simulator (which has no Bluetooth), in SwiftUI previews and for demos.
///
/// It sends the same `EegChunk` type as a real headset, so the rest of the app cannot tell
/// the difference. Flip `eyesClosed` to make the alpha waves grow, like a real brain would.
@Observable
@MainActor
final class SimulatedHeadset {

    static let channels = ["O1", "O2"]
    static let sampleRate = 250
    static let samplesPerChunk = 10   // 25 chunks per second, close to a real headset

    /// Set from the UI. Alpha grows over a few seconds after this becomes true.
    var eyesClosed = false

    func stream() -> AsyncThrowingStream<EegChunk, Error> {
        AsyncThrowingStream { continuation in
            let task = Task { @MainActor in
                var signal = FakeEEG(sampleRate: Self.sampleRate)
                var sampleIndex = 0

                while !Task.isCancelled {
                    var samples: [Float] = []
                    for _ in 0..<Self.samplesPerChunk {
                        for _ in Self.channels {
                            samples.append(Float(signal.value()))
                        }
                        signal.advance(eyesClosed: self.eyesClosed)
                    }

                    continuation.yield(EegChunk(
                        deviceId: DeviceId("simulated"),
                        channels: Self.channels,
                        srate: Self.sampleRate,
                        samples: samples,
                        sampleCount: Self.samplesPerChunk,
                        accel: nil,
                        gyro: nil,
                        firstSampleIndex: sampleIndex,
                        hostTimeNs: DispatchTime.now().uptimeNanoseconds,
                        isDummy: Array(repeating: false, count: Self.samplesPerChunk),
                        contact: Array(repeating: true, count: Self.channels.count),
                        batteryPct: 100
                    ))
                    sampleIndex += Self.samplesPerChunk

                    let chunkDuration = Double(Self.samplesPerChunk) / Double(Self.sampleRate)
                    try? await Task.sleep(nanoseconds: UInt64(chunkDuration * 1_000_000_000))
                }
                continuation.finish()
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }
}

/// Random noise plus theta (6 Hz), alpha (10 Hz) and beta (20 Hz) rhythms, in microvolts.
private struct FakeEEG {
    let sampleRate: Int
    private var time = 0.0
    private var alphaAmplitude = 4.0

    /// One sample of one channel (each call gets its own random noise).
    func value() -> Double {
        let noise = (Double.random(in: -1...1) + Double.random(in: -1...1) + Double.random(in: -1...1)) * 6
        let theta = 4 * sin(2 * .pi * 6 * time)
        let alpha = alphaAmplitude * sin(2 * .pi * 10 * time)
        let beta = 3 * sin(2 * .pi * 20 * time)
        return noise + theta + alpha + beta
    }

    /// Moves to the next sample. Like in a real brain, alpha grows slowly (about 5 s) while
    /// relaxing with the eyes closed, and drops almost at once when the eyes open.
    mutating func advance(eyesClosed: Bool) {
        let target = eyesClosed ? 9.0 : 4.0
        let speed = eyesClosed ? 0.0008 : 0.01
        alphaAmplitude += (target - alphaAmplitude) * speed
        time += 1.0 / Double(sampleRate)
    }
}
