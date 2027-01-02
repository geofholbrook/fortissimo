import AppKit
import FFBetaTesterCore
import SwiftUI

@main
struct FFBetaTesterApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup("FFBetaTester") {
            ContentView()
                .environmentObject(model)
                .frame(minWidth: 640, minHeight: 680)
                .onAppear {
                    appDelegate.model = model
                    model.onAppear()
                }
        }
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate {
    var model: AppModel?

    func applicationWillTerminate(_ notification: Notification) {
        model?.stopServerNow()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }
}
