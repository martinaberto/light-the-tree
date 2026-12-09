/// The four bulb colours, in the order they light up.
enum BulbColor: CaseIterable {
    case red, teal, purple, yellow

    /// 0 for the first colour to light, 3 for the last.
    var lightingOrder: Int { BulbColor.allCases.firstIndex(of: self)! }
}

/// The rules of the game. Knows nothing about headsets: four times a second it receives the
/// latest alpha ratio and decides which lights are on.
///
/// "Relaxation" is where your alpha is between your two calibration levels:
///   0 = your eyes-open alpha,  1 = your eyes-closed alpha.
///
/// Hold relaxation above the next level for a moment and the next colour lights up, all bulbs
/// of that colour together. Lit bulbs stay lit. After all four colours, the star.
struct ChristmasTree {

    // MARK: - Settings (tune these if the game feels too easy or too hard)

    /// Relaxation needed for each colour, in `BulbColor` order: red, teal, purple, yellow.
    static let colorLevels = [0.2, 0.4, 0.6, 0.8]
    static let colorHoldSeconds = 2.0

    /// Relaxation needed for the star, once every colour is lit.
    static let starLevel = 0.9
    static let starHoldSeconds = 4.0

    /// Readings from the first seconds are skipped: the player is still settling in, and the
    /// meter's 4-second window still holds signal from before the game started.
    static let warmUpSeconds = 4.0

    /// 0...1: how strongly each new reading moves the smoothed value. Lower = steadier, slower.
    static let smoothing = 0.3

    /// Some people's alpha barely changes when they close their eyes. The distance between the
    /// two calibration levels is never taken as less than 20% of the eyes-open level.
    static let minimumAlphaRise = 0.2

    /// The bulbs, row by row from the top of the tree.
    static let layout: [[BulbColor]] = [
        [.yellow],
        [.red, .teal],
        [.yellow, .purple, .yellow],
        [.red, .teal, .yellow, .purple],
        [.yellow, .red, .teal, .yellow, .purple],
        [.yellow, .red, .teal, .yellow, .purple, .yellow],
        [.red, .teal, .yellow, .purple, .yellow, .red, .teal],
        [.yellow, .purple, .yellow, .red, .teal, .yellow, .purple, .yellow],
    ]
    static let bulbCount = layout.joined().count   // 36

    // MARK: - State

    enum Event {
        case colorLit(BulbColor)
        case starLit
    }

    let eyesOpenAlpha: Double
    let eyesClosedAlpha: Double

    /// How many colours are lit (0...4).
    private(set) var litColors = 0
    private(set) var starLit = false

    /// 0...1, see the explanation at the top.
    private(set) var relaxation = 0.0
    private(set) var smoothedAlpha: Double?

    /// Game time, for the win screen.
    private(set) var elapsedSeconds = 0.0

    private var secondsAboveNextLevel = 0.0

    init(eyesOpenAlpha: Double, eyesClosedAlpha: Double) {
        self.eyesOpenAlpha = eyesOpenAlpha
        self.eyesClosedAlpha = eyesClosedAlpha
    }

    func isLit(_ color: BulbColor) -> Bool {
        color.lightingOrder < litColors
    }

    var litBulbs: Int {
        Self.layout.joined().filter { isLit($0) }.count
    }

    // MARK: - Update

    /// Call with every new alpha ratio. `seconds` is the time since the previous reading.
    /// Returns an event when a new colour or the star has just lit up.
    mutating func update(alphaRatio: Double, seconds: Double) -> Event? {
        guard !starLit else { return nil }   // The game is won.
        elapsedSeconds += seconds
        guard elapsedSeconds > Self.warmUpSeconds else { return nil }

        // 1. Smooth: move part of the way towards the new reading.
        let previous = smoothedAlpha ?? alphaRatio
        let smoothed = previous + Self.smoothing * (alphaRatio - previous)
        smoothedAlpha = smoothed

        // 2. Relaxation: 0 at the eyes-open level, 1 at the eyes-closed level.
        let range = max(eyesClosedAlpha - eyesOpenAlpha, eyesOpenAlpha * Self.minimumAlphaRise)
        relaxation = min(1, max(0, (smoothed - eyesOpenAlpha) / range))

        // 3. The next light: the next colour, or the star when every colour is lit.
        let allColorsLit = litColors == BulbColor.allCases.count
        let level = allColorsLit ? Self.starLevel : Self.colorLevels[litColors]
        let holdSeconds = allColorsLit ? Self.starHoldSeconds : Self.colorHoldSeconds

        if relaxation >= level {
            secondsAboveNextLevel += seconds
        } else {
            secondsAboveNextLevel = 0
        }
        guard secondsAboveNextLevel >= holdSeconds else { return nil }
        secondsAboveNextLevel = 0

        if allColorsLit {
            starLit = true
            return .starLit
        }
        let color = BulbColor.allCases[litColors]
        litColors += 1
        return .colorLit(color)
    }
}
