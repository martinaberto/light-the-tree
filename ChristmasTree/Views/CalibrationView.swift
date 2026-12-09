import SwiftUI

/// Signal check, then 10 s eyes open, then 10 s eyes closed.
struct CalibrationView: View {
    let model: TreeViewModel

    private var calibration: Calibration { model.calibration }
    private var step: Calibration.Step { calibration.step }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScreenHeader(title: "Calibration") {
                Text(step == .done ? "Done" : "Step \(step.rawValue) of 3")
            }

            Text(title)
                .screenTitle()
                .lineLimit(1)                // always one line: shrink a little on small phones
                .minimumScaleFactor(0.7)     // or with large text, instead of wrapping
                .padding(.top, 20)
            Text(subtitle)
                .screenSubtitle()
                .padding(.top, 8)

            ring
                .frame(maxWidth: .infinity)
                .padding(.vertical, 28)

            VStack(spacing: 10) {
                row("Headset fit and signal", for: .signalCheck)
                row("Eyes open, \(Int(Calibration.recordSeconds)) s", for: .eyesOpen)
                row("Eyes closed, \(Int(Calibration.recordSeconds)) s", for: .eyesClosed)
            }

            Spacer(minLength: 16)

            HStack(spacing: 12) {
                Button("Restart") { model.restartCalibration() }
                    .buttonStyle(SecondaryButtonStyle())
                Button("Start lighting") { model.startLighting() }
                    .buttonStyle(PrimaryButtonStyle())
                    .disabled(step != .done)
            }
        }
        .padding(.horizontal, 24)
        .padding(.bottom, 16)
    }

    // MARK: - Texts

    private var title: String {
        switch (step, calibration.isRecording) {
        case (.signalCheck, _):    return "Checking the fit"
        case (.eyesOpen, false):   return "Eyes open first"
        case (.eyesOpen, true):    return "Keep eyes open"
        case (.eyesClosed, false): return "Now eyes closed"
        case (.eyesClosed, true):  return "Now close your eyes"
        case (.done, _):           return "All set"
        }
    }

    private var subtitle: String {
        switch (step, calibration.isRecording) {
        case (.signalCheck, _):
            return "Sit still while we check that every electrode touches your skin."
        case (.eyesOpen, false):
            return "When you're ready, tap “Eyes open” below. Then look at the screen and breathe normally for 10 seconds."
        case (.eyesOpen, true):
            return "Look at the screen and breathe normally. We'll chime when it's done."
        case (.eyesClosed, false):
            return "Tap “Eyes closed” below, then close your eyes. We'll chime when it's done, so you don't need to watch the screen."
        case (.eyesClosed, true):
            return "Sit still and breathe normally. We'll chime when it's done, so you don't need to watch the screen."
        case (.done, _):
            return "Open your eyes. Now we know your calm level, so let's light the tree."
        }
    }

    // MARK: - Countdown ring

    private var ring: some View {
        ZStack {
            Circle()
                .stroke(Theme.track, lineWidth: 14)
            Circle()
                .trim(from: 0, to: ringFraction)
                .stroke(Theme.accent, style: StrokeStyle(lineWidth: 14, lineCap: .round))
                .rotationEffect(.degrees(-90))
                .animation(.linear(duration: 0.25), value: ringFraction)

            VStack(spacing: 2) {
                switch step {
                case .signalCheck:
                    Image(systemName: "waveform.path")
                        .font(.system(size: 40, weight: .semibold))
                    Text("checking")
                        .font(.system(size: 14))
                        .foregroundStyle(Theme.textSecondary)
                case .eyesOpen, .eyesClosed:
                    Text(clock(Calibration.recordSeconds - calibration.secondsInStep))
                        .font(.system(size: 52, weight: .bold).monospacedDigit())
                    Text(calibration.isRecording ? "left" : "tap below to start")
                        .font(.system(size: 14))
                        .foregroundStyle(Theme.textSecondary)
                case .done:
                    Image(systemName: "checkmark")
                        .font(.system(size: 48, weight: .bold))
                }
            }
            .foregroundStyle(Theme.textPrimary)
        }
        .frame(width: 200, height: 200)
    }

    /// Signal check: fills up while the signal is good. Recording: the time left, emptying.
    private var ringFraction: Double {
        switch step {
        case .signalCheck:
            return calibration.secondsInStep / Calibration.signalCheckSeconds
        case .eyesOpen, .eyesClosed:
            return 1 - calibration.secondsInStep / Calibration.recordSeconds
        case .done:
            return 1
        }
    }

    // MARK: - Checklist

    /// One checklist row. The eyes-open and eyes-closed rows are buttons: tapping the row that
    /// is next starts its recording.
    private func row(_ title: String, for rowStep: Calibration.Step) -> some View {
        let isDone = step.rawValue > rowStep.rawValue
        let isActive = step == rowStep
        let isTappable = isActive && calibration.isWaitingForTap

        return Button {
            model.startCalibrationRecording()
        } label: {
            Card(highlighted: isActive) {
                HStack(spacing: 12) {
                    Image(systemName: isDone ? "checkmark.circle" : isTappable ? "play.circle" : isActive ? "clock" : "circle")
                        .font(.system(size: 20))
                        .foregroundStyle(isDone || isTappable ? Theme.accent : isActive ? Theme.gold : Theme.border)
                    Text(title)
                        .font(.system(size: 16, weight: isActive ? .semibold : .regular))
                        .foregroundStyle(Theme.textPrimary)
                    Spacer()
                    Text(status(for: rowStep, isDone: isDone, isActive: isActive, isTappable: isTappable))
                        .font(.system(size: 14, weight: isTappable ? .semibold : .regular))
                        .foregroundStyle(isTappable ? Theme.accent : isActive ? Theme.gold : Theme.textSecondary)
                }
            }
        }
        .buttonStyle(.plain)
        .allowsHitTesting(isTappable)
    }

    private func status(for rowStep: Calibration.Step, isDone: Bool, isActive: Bool, isTappable: Bool) -> String {
        // The signal row always shows the live contact, also during the recordings.
        if rowStep == .signalCheck {
            let badElectrodes = model.electrodesWithoutContact
            if !badElectrodes.isEmpty { return "Adjust " + badElectrodes.joined(separator: ", ") }
            return isActive ? "Checking" : "Good"
        }
        if isDone { return "Done" }
        if isTappable { return "Tap to start" }
        if isActive { return "Recording" }
        return "Waiting"
    }
}
