import SwiftUI

/// Colours and text styles from the design.
enum Theme {
    static let background = Color(hex: 0x0B111C)
    static let card = Color(hex: 0x131B29)
    static let cardHighlight = Color(hex: 0x17233A)
    static let border = Color(hex: 0x2A3448)
    static let track = Color(hex: 0x1C2638)

    static let textPrimary = Color(hex: 0xE9EDF5)
    static let textSecondary = Color(hex: 0x9AA4B8)

    static let accent = Color(hex: 0x5BE3C4)      // Ring, checkmarks, progress bar
    static let button = Color(hex: 0x2E8A76)      // Primary button
    static let gold = Color(hex: 0xF4C24D)        // "YOU WIN!", star, recording status

    static let bulbOff = Color(hex: 0x29334A)
    static let starOff = Color(hex: 0x3A4663)
    static let trunk = Color(hex: 0x29324A)
}

extension BulbColor {
    var color: Color {
        switch self {
        case .red:    return Color(hex: 0xEE6B5D)
        case .teal:   return Color(hex: 0x52DFC0)
        case .purple: return Color(hex: 0xA79CFF)
        case .yellow: return Color(hex: 0xF5C34F)
        }
    }
}

extension Color {
    /// `Color(hex: 0x0B111C)`
    init(hex: UInt32) {
        self.init(
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255
        )
    }
}

extension Text {
    func screenTitle() -> some View {
        self.font(.system(size: 34, weight: .bold))
            .foregroundStyle(Theme.textPrimary)
    }

    func screenSubtitle() -> some View {
        self.font(.system(size: 16))
            .foregroundStyle(Theme.textSecondary)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// "4:38"
func clock(_ seconds: Double) -> String {
    let whole = Int(seconds.rounded())
    return String(format: "%d:%02d", whole / 60, whole % 60)
}
