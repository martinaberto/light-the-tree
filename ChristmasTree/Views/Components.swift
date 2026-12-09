import SwiftUI

/// The BrainAccess logo (or a screen name) on the left, something small on the right.
struct ScreenHeader<Trailing: View>: View {
    /// `nil` shows the BrainAccess logo.
    var title: String? = nil
    @ViewBuilder var trailing: Trailing

    var body: some View {
        HStack {
            if let title {
                Text(title)
                    .font(.system(size: 17, weight: .heavy))
                    .foregroundStyle(Theme.textPrimary)
            } else {
                Image("BrainAccessLogo")
                    .resizable()
                    .scaledToFit()
                    .frame(height: 14)
                    .accessibilityLabel("BrainAccess")
            }
            Spacer()
            trailing
                .font(.system(size: 14))
                .foregroundStyle(Theme.textSecondary)
        }
        .frame(height: 36)
    }
}

/// "● HALO connected"
struct StatusPill: View {
    let text: String

    var body: some View {
        HStack(spacing: 7) {
            Circle()
                .fill(Theme.accent)
                .frame(width: 8, height: 8)
            Text(text)
                .font(.system(size: 14, weight: .medium))
                .foregroundStyle(Theme.textPrimary)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 7)
        .background(Theme.card, in: Capsule())
    }
}

/// The filled teal button on the right of each screen.
struct PrimaryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 17, weight: .bold))
            .foregroundStyle(isEnabled ? Color.white : Theme.textSecondary.opacity(0.6))
            .frame(maxWidth: .infinity, minHeight: 54)
            .background(isEnabled ? Theme.button : Theme.track, in: RoundedRectangle(cornerRadius: 16))
            .opacity(configuration.isPressed ? 0.8 : 1)
    }
}

/// The outlined button on the left of each screen.
struct SecondaryButtonStyle: ButtonStyle {
    /// `true` when it is the only button and should span the screen.
    var fillsWidth = false

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.system(size: 17, weight: .bold))
            .foregroundStyle(Theme.textPrimary)
            .padding(.horizontal, 20)
            .frame(minWidth: 114, maxWidth: fillsWidth ? .infinity : nil, minHeight: 54)
            .overlay(RoundedRectangle(cornerRadius: 16).stroke(Theme.border, lineWidth: 1))
            .opacity(configuration.isPressed ? 0.6 : 1)
    }
}

/// Rounded dark card.
struct Card<Content: View>: View {
    var highlighted = false
    @ViewBuilder var content: Content

    var body: some View {
        content
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(highlighted ? Theme.cardHighlight : Theme.card, in: RoundedRectangle(cornerRadius: 14))
            .overlay(
                RoundedRectangle(cornerRadius: 14)
                    .stroke(highlighted ? Theme.accent.opacity(0.6) : .clear, lineWidth: 1)
            )
    }
}
