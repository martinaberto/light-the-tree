import SwiftUI

/// The tree from the design: rows of bulbs (`ChristmasTree.layout`), a star and a trunk.
/// It shrinks to fit the space it is given.
struct TreeView: View {
    /// How many colours are lit, in `BulbColor` order (0...4).
    var litColors: Int
    var starLit: Bool

    private let bulbSize: CGFloat = 13
    private let spacing: CGFloat = 23
    private let starHeight: CGFloat = 34
    private let trunkSize = CGSize(width: 22, height: 30)

    var body: some View {
        GeometryReader { geometry in
            let scale = min(1, geometry.size.width / naturalSize.width, geometry.size.height / naturalSize.height)
            tree
                .scaleEffect(scale)
                .frame(width: geometry.size.width, height: geometry.size.height)
        }
        .frame(minHeight: naturalSize.height * 0.6)
        .animation(.easeInOut(duration: 0.8), value: litColors)
        .animation(.easeInOut(duration: 1.2), value: starLit)
    }

    private var tree: some View {
        VStack(spacing: spacing) {
            star
            ForEach(ChristmasTree.layout.indices, id: \.self) { row in
                HStack(spacing: spacing) {
                    ForEach(ChristmasTree.layout[row].indices, id: \.self) { column in
                        bulb(ChristmasTree.layout[row][column])
                    }
                }
            }
            RoundedRectangle(cornerRadius: 4)
                .fill(Theme.trunk)
                .frame(width: trunkSize.width, height: trunkSize.height)
        }
    }

    private var naturalSize: CGSize {
        let rows = CGFloat(ChristmasTree.layout.count)
        let widestRow = CGFloat(ChristmasTree.layout.map(\.count).max() ?? 1)
        return CGSize(
            width: widestRow * bulbSize + (widestRow - 1) * spacing,
            height: starHeight + rows * bulbSize + trunkSize.height + (rows + 1) * spacing
        )
    }

    private var star: some View {
        ZStack {
            // Warm halo behind the lit star.
            Circle()
                .fill(RadialGradient(colors: [Theme.gold.opacity(0.35), .clear],
                                     center: .center, startRadius: 0, endRadius: 70))
                .frame(width: 140, height: 140)
                .opacity(starLit ? 1 : 0)

            Image(systemName: starLit ? "star.fill" : "star")
                .font(.system(size: 30))
                .foregroundStyle(starLit ? Theme.gold : Theme.starOff)
                .shadow(color: starLit ? Theme.gold : .clear, radius: 10)
        }
        .frame(height: starHeight)
    }

    private func bulb(_ color: BulbColor) -> some View {
        let isLit = color.lightingOrder < litColors
        return Circle()
            .fill(isLit ? color.color : Theme.bulbOff)
            .frame(width: bulbSize, height: bulbSize)
            .shadow(color: isLit ? color.color.opacity(0.9) : .clear, radius: 5)
            .shadow(color: isLit ? color.color.opacity(0.5) : .clear, radius: 12)
    }
}

/// Slowly falling snowflakes, for the win screen.
struct SnowView: View {
    private struct Flake {
        let x = Double.random(in: 0...1)
        let y = Double.random(in: 0...1)
        let speed = Double.random(in: 0.01...0.03)   // Screen heights per second
        let size = Double.random(in: 2...4)
    }

    @State private var flakes = (0..<40).map { _ in Flake() }

    var body: some View {
        TimelineView(.animation) { timeline in
            Canvas { context, size in
                let time = timeline.date.timeIntervalSinceReferenceDate
                for flake in flakes {
                    let y = (flake.y + time * flake.speed).truncatingRemainder(dividingBy: 1)
                    let sway = sin(time * 0.5 + flake.x * 10) * 0.01
                    let rect = CGRect(x: (flake.x + sway) * size.width, y: y * size.height,
                                      width: flake.size, height: flake.size)
                    context.fill(Circle().path(in: rect), with: .color(.white.opacity(0.35)))
                }
            }
        }
        .allowsHitTesting(false)
    }
}

#Preview {
    TreeView(litColors: 2, starLit: false)
        .padding()
        .background(Theme.background)
}
