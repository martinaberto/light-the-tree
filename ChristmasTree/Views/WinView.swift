import SwiftUI

/// Every light is on.
struct WinView: View {
    let model: TreeViewModel
    let tree: ChristmasTree

    var body: some View {
        ZStack {
            SnowView()
                .ignoresSafeArea()

            VStack(spacing: 0) {
                ScreenHeader {
                    Text("Full tree in \(clock(tree.elapsedSeconds))")
                }

                Text("YOU WIN!")
                    .font(.system(size: 52, weight: .heavy))
                    .foregroundStyle(Theme.gold)
                    .padding(.top, 16)
                Text("Happy holidays")
                    .font(.system(size: 24, weight: .bold))
                    .foregroundStyle(Theme.textPrimary)

                TreeView(litColors: BulbColor.allCases.count, starLit: true)
                    .padding(.vertical, 16)

                Text("All \(ChristmasTree.bulbCount) lights are on.")
                    .font(.system(size: 16))
                    .foregroundStyle(Theme.textSecondary)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)

                Spacer(minLength: 16)

                HStack(spacing: 12) {
                    Button("Play again") { model.playAgain() }
                        .buttonStyle(SecondaryButtonStyle())
                    ShareLink(item: shareImage, preview: SharePreview("My Christmas tree", image: shareImage)) {
                        Text("Share your tree")
                    }
                    .buttonStyle(PrimaryButtonStyle())
                }
            }
            .padding(.horizontal, 24)
            .padding(.bottom, 16)
        }
    }

    /// A picture of the lit tree to share.
    @MainActor
    private var shareImage: Image {
        let card = VStack(spacing: 20) {
            Text("I lit this tree with my brain")
                .font(.system(size: 24, weight: .bold))
                .foregroundStyle(Theme.textPrimary)
            TreeView(litColors: BulbColor.allCases.count, starLit: true)
                .frame(width: 300, height: 400)
            Text("Full tree in \(clock(tree.elapsedSeconds)) · BrainAccess")
                .font(.system(size: 16))
                .foregroundStyle(Theme.textSecondary)
        }
        .padding(32)
        .background(Theme.background)

        let renderer = ImageRenderer(content: card)
        renderer.scale = 3
        if let uiImage = renderer.uiImage {
            return Image(uiImage: uiImage)
        }
        return Image(systemName: "tree")
    }
}
