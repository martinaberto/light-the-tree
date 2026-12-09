import SwiftUI

/// First screen: connect a headset or try the demo.
struct WelcomeView: View {
    let model: TreeViewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScreenHeader { EmptyView() }

            Text("Light the tree")
                .screenTitle()
                .padding(.top, 20)
            Text("A Christmas tree you light up with your brain. Put on your BrainAccess headset, switch it on and connect.")
                .screenSubtitle()
                .padding(.top, 8)

            TreeView(litColors: 0, starLit: false)
                .padding(.vertical, 20)

            // Shown after a failed connection or a lost headset.
            if case .failed(let message) = model.connection {
                Card { Label(message, systemImage: "exclamationmark.triangle") }
                    .foregroundStyle(Theme.gold)
            }

            HStack(spacing: 12) {
                Button("Try demo") { model.startDemo() }
                    .buttonStyle(SecondaryButtonStyle())
                Button("Connect headset") { model.chooseHeadset() }
                    .buttonStyle(PrimaryButtonStyle())
            }
            .padding(.top, 16)
        }
        .padding(.horizontal, 24)
        .padding(.bottom, 16)
    }
}
