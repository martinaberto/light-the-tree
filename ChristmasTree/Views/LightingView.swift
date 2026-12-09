import SwiftUI

/// The game: relax and watch (or listen to) the tree light up.
struct LightingView: View {
    let model: TreeViewModel
    let tree: ChristmasTree

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScreenHeader {
                Menu {
                    Button("Disconnect", role: .destructive) { model.disconnect() }
                } label: {
                    StatusPill(text: "\(model.deviceName) connected")
                }
            }

            Text("Light the tree")
                .screenTitle()
                .padding(.top, 20)
            Text("Close your eyes and breathe slowly. As you calm down, the lights come on one colour at a time.")
                .screenSubtitle()
                .padding(.top, 8)

            TreeView(litColors: tree.litColors, starLit: tree.starLit)
                .padding(.vertical, 16)

            calmCard

            if model.isDemo {
                Toggle(isOn: Bindable(model.simulator).eyesClosed) {
                    Text("Demo: simulate eyes closed")
                        .font(.system(size: 14))
                        .foregroundStyle(Theme.textSecondary)
                }
                .tint(Theme.accent)
                .padding(.top, 12)
            }

            HStack(spacing: 12) {
                Button("Calibrate") { model.restartCalibration() }
                    .buttonStyle(SecondaryButtonStyle())
                Button(model.isPaused ? "Resume session" : "Pause session") { model.togglePause() }
                    .buttonStyle(PrimaryButtonStyle())
            }
            .padding(.top, 16)
        }
        .padding(.horizontal, 24)
        .padding(.bottom, 16)
    }

    private var calmCard: some View {
        Card {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text(model.isPaused ? "Paused" : "Calm (alpha)")
                        .foregroundStyle(Theme.textSecondary)
                    Spacer()
                    Text("\(tree.litBulbs) of \(ChristmasTree.bulbCount) lights")
                        .fontWeight(.bold)
                        .foregroundStyle(Theme.textPrimary)
                }
                .font(.system(size: 15))

                GeometryReader { geometry in
                    ZStack(alignment: .leading) {
                        Capsule().fill(Theme.track)
                        Capsule().fill(Theme.accent)
                            .frame(width: geometry.size.width * tree.relaxation)
                            .animation(.easeOut(duration: 0.25), value: tree.relaxation)
                    }
                }
                .frame(height: 8)

                if !model.electrodesWithoutContact.isEmpty {
                    Label("Check electrode " + model.electrodesWithoutContact.joined(separator: ", "),
                          systemImage: "exclamationmark.triangle")
                        .font(.system(size: 13))
                        .foregroundStyle(Theme.gold)
                }
            }
        }
    }
}
