import AVFoundation
import UIKit

/// Soft chimes and a gentle vibration, so players know what is happening with their eyes closed.
///
/// The chimes are synthesised (a sine "bell" that fades out), so the app needs no sound files.
/// Each event has its own notes, rising as the tree fills up.
@MainActor
final class Feedback {

    private let engine = AVAudioEngine()
    private let player = AVAudioPlayerNode()
    private let format = AVAudioFormat(standardFormatWithSampleRate: 44_100, channels: 1)!
    private let haptics = UIImpactFeedbackGenerator(style: .soft)

    init() {
        engine.attach(player)
        engine.connect(player, to: engine.mainMixerNode, format: format)
    }

    // MARK: - Events

    func calibrationStepFinished(next: Calibration.Step) {
        switch next {
        case .signalCheck: break
        case .eyesOpen:    play(notes: [880])                    // Signal is good
        case .eyesClosed:  play(notes: [784, 1047])              // Eyes-open recording done
        case .done:        play(notes: [1047, 1319, 1568])       // Done, open your eyes
        }
    }

    func colorLit(_ color: BulbColor) {
        let notes = [523.0, 659.0, 784.0, 1047.0]                // C5, E5, G5, C6
        play(notes: [notes[color.lightingOrder]])
    }

    func starLit() {
        play(notes: [1047, 1319, 1568, 2093], spacing: 0.18)     // C6, E6, G6, C7
    }

    // MARK: - Sound

    private func play(notes: [Double], spacing: Double = 0.15) {
        haptics.impactOccurred(intensity: 0.7)

        let sampleRate = format.sampleRate
        let duration = spacing * Double(notes.count) + 1.5
        let frameCount = AVAudioFrameCount(duration * sampleRate)
        guard let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: frameCount),
              let samples = buffer.floatChannelData?[0] else { return }
        buffer.frameLength = frameCount

        for frame in 0..<Int(frameCount) {
            let time = Double(frame) / sampleRate
            var value = 0.0
            for (index, frequency) in notes.enumerated() {
                let t = time - Double(index) * spacing   // Each note starts a little later.
                guard t >= 0 else { continue }
                let fade = exp(-3 * t)
                value += (sin(2 * .pi * frequency * t) + 0.3 * sin(2 * .pi * 2 * frequency * t)) * fade
            }
            samples[frame] = Float(value * 0.15)
        }

        if !engine.isRunning {
            // `.playback` plays even with the silent switch on: the player has their eyes closed
            // and relies on the sound. `.mixWithOthers` keeps any music playing.
            try? AVAudioSession.sharedInstance().setCategory(.playback, options: [.mixWithOthers])
            try? AVAudioSession.sharedInstance().setActive(true)
            try? engine.start()
        }
        player.scheduleBuffer(buffer)
        if !player.isPlaying {
            player.play()
        }
    }
}
