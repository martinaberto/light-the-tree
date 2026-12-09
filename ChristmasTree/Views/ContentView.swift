import SwiftUI

/// Shows the screen the game is on. All logic lives in `TreeViewModel`; the views only draw.
struct ContentView: View {
    @State private var model = TreeViewModel()

    var body: some View {
        ZStack {
            Theme.background
                .ignoresSafeArea()

            switch model.screen {
            case .welcome:
                WelcomeView(model: model)
                    .transition(.opacity)
            case .choosingHeadset:
                HeadsetPickerView(model: model)
                    .transition(.opacity)
            case .calibration:
                CalibrationView(model: model)
                    .transition(.opacity)
            case .lighting:
                if let tree = model.tree {
                    LightingView(model: model, tree: tree)
                        .transition(.opacity)
                }
            case .won:
                if let tree = model.tree {
                    WinView(model: model, tree: tree)
                        .transition(.opacity)
                }
            }
        }
        .animation(.easeInOut(duration: 0.4), value: model.screen)
        .preferredColorScheme(.dark)
    }
}

#Preview {
    ContentView()
}
