import SwiftUI

@main
struct DoseLumaServerApp: App {
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var store = MedicationStore()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(UserSession.shared)
                .environmentObject(ServerConfiguration.shared)
                .environmentObject(store)
                .onAppear {
                    WatchSessionManager.shared.activate(store: store)
                    SyncService.shared.register(store: store)
                    Task { await APIClient.shared.checkConnection() }
                    NotificationManager.shared.requestPermission()
                }
                .onChange(of: scenePhase) { _, phase in
                    if phase == .active, UserSession.shared.isLoggedIn {
                        BackendClient.shared.connect()
                    }
                }
                .frame(minWidth: 480, minHeight: 600)
        }
        .windowStyle(.titleBar)
        .defaultSize(width: 560, height: 800)
    }
}
