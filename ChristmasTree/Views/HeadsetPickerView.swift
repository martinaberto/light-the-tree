import SwiftUI
import BrainAccessKit

/// "Choose your headset": every headset the scan finds, live. Tap one to connect.
struct HeadsetPickerView: View {
    let model: TreeViewModel

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ScreenHeader { EmptyView() }

            Text("Choose your headset")
                .screenTitle()
                .padding(.top, 20)
            Text("Switch on your headset and pick it below. Its name ends with the number printed on it, for example BA HALO 108.")
                .screenSubtitle()
                .padding(.top, 8)

            ScrollView {
                VStack(spacing: 10) {
                    ForEach(model.foundHeadsets, id: \.id) { device in
                        row(device)
                    }
                    if !model.isConnecting {
                        searching
                    }
                }
            }
            .padding(.top, 24)

            Button("Cancel") { model.cancelChoosingHeadset() }
                .buttonStyle(SecondaryButtonStyle(fillsWidth: true))
                .padding(.top, 16)
        }
        .padding(.horizontal, 24)
        .padding(.bottom, 16)
    }

    private func row(_ device: DiscoveredDevice) -> some View {
        let isConnectingThis = model.connection == .connecting(name: device.name)

        return Button {
            model.connect(to: device)
        } label: {
            Card(highlighted: isConnectingThis) {
                HStack(spacing: 14) {
                    Image(systemName: "brain.head.profile")
                        .font(.system(size: 24))
                        .foregroundStyle(Theme.accent)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(device.name)
                            .font(.system(size: 17, weight: .semibold))
                            .foregroundStyle(Theme.textPrimary)
                        Text(isConnectingThis ? "Connecting…" : device.model.rawValue.uppercased())
                            .font(.system(size: 14))
                            .foregroundStyle(isConnectingThis ? Theme.gold : Theme.textSecondary)
                    }
                    Spacer()
                    if isConnectingThis {
                        ProgressView()
                            .tint(Theme.accent)
                    } else {
                        Image(systemName: "cellularbars", variableValue: signalStrength(device.rssi))
                            .foregroundStyle(Theme.accent)
                    }
                }
            }
        }
        .buttonStyle(.plain)
        .allowsHitTesting(!model.isConnecting)
        .opacity(model.isConnecting && !isConnectingThis ? 0.4 : 1)
    }

    /// Spinner while scanning, plus tips when nothing has been found for a while.
    private var searching: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 10) {
                ProgressView()
                    .tint(Theme.textSecondary)
                Text(model.foundHeadsets.isEmpty ? "Looking for headsets…" : "Looking for more headsets…")
                    .font(.system(size: 15))
                    .foregroundStyle(Theme.textSecondary)
            }
            .padding(.horizontal, 4)
            .padding(.vertical, 8)

            if model.isScanSlow && model.foundHeadsets.isEmpty {
                Card {
                    Label("No headset found yet. Check that it is switched on and charged, close to the phone, and not connected to another phone, and that Bluetooth is on.",
                          systemImage: "exclamationmark.triangle")
                        .font(.system(size: 14))
                        .foregroundStyle(Theme.gold)
                }
            }
        }
    }

    /// RSSI (dBm) to 0...1 for the signal bars: -45 or closer is full, -95 is almost empty.
    private func signalStrength(_ rssi: Int) -> Double {
        min(1, max(0.1, Double(rssi + 95) / 50))
    }
}
