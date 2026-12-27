import AppKit
import FFBetaTesterCore
import Foundation
import SwiftUI

@MainActor
final class AppModel: ObservableObject {
    @Published var copyPath = ""
    @Published var librariesPath = ""
    @Published var installedVersion = "none"
    @Published var tags: [VersionTag] = []
    @Published var selectedTag: String?
    @Published var serverOn = false
    @Published var status = "Installing fortissimo."
    @Published var busy = false

    private let librariesKey = "FFBetaTester.librariesPath"
    private let client = GitHubClient()
    private let server = DevServerController()
    private var pollTask: Task<Void, Never>?

    var isClone: Bool {
        guard !copyPath.isEmpty else {
            return false
        }
        return classifyCopy(at: URL(fileURLWithPath: copyPath)) == .clone
    }

    var actionTitle: String {
        isClone ? "Check Out" : "Install"
    }

    func onAppear() {
        copyPath = applicationSupportFortissimoURL().path
        if let saved = UserDefaults.standard.string(forKey: librariesKey), !saved.isEmpty {
            librariesPath = saved
        } else {
            librariesPath = defaultOpenMusicLibrariesURL().path
            UserDefaults.standard.set(librariesPath, forKey: librariesKey)
        }
        startPolling()
        Task { await prepareSource() }
        Task { await refreshTags() }
    }

    func chooseLibraries() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.prompt = "Choose"
        panel.message = "Choose the folder where OpenMusic keeps libraries."
        panel.directoryURL = URL(fileURLWithPath: librariesPath.isEmpty ? defaultOpenMusicLibrariesURL().path : librariesPath)
        guard panel.runModal() == .OK, let url = panel.url else {
            return
        }
        librariesPath = url.path
        UserDefaults.standard.set(librariesPath, forKey: librariesKey)
        Task {
            do {
                try await updateLibraryLink()
            } catch {
                status = error.localizedDescription
            }
        }
    }

    func refreshTags() async {
        do {
            tags = try await client.listTags()
            if selectedTag == nil {
                selectedTag = tags.first?.name
            }
            if tags.isEmpty {
                status = "No tags are published yet. Install will use main."
            }
        } catch {
            status = error.localizedDescription
        }
    }

    func installOrCheckout() {
        Task { await performInstallOrCheckout() }
    }

    func toggleServer() {
        Task { await performToggleServer() }
    }

    func stopServer() {
        server.stop()
        serverOn = false
    }

    private func prepareSource() async {
        let url = URL(fileURLWithPath: copyPath)
        busy = true
        defer { busy = false }
        do {
            switch actionForCopy(at: url) {
            case .useClone, .useArchive:
                refreshInstalledVersion()
                try await updateLibraryLink()
                status = "Using \(url.path)"
            case .installArchive:
                try await installDefaultVersion(into: url)
            case .confirmReplaceThenInstall:
                if confirmReplace(url) {
                    try await installDefaultVersion(into: url)
                } else {
                    status = BetaTesterError.replaceDeclined.localizedDescription
                }
            }
        } catch {
            status = error.localizedDescription
        }
    }

    private func performInstallOrCheckout() async {
        guard !copyPath.isEmpty else {
            status = "Choose a local folder first."
            return
        }
        let ref = selectedTag ?? (tags.first?.name ?? "main")
        let url = URL(fileURLWithPath: copyPath)
        busy = true
        defer { busy = false }
        do {
            stopServer()
            if classifyCopy(at: url) == .clone {
                try checkoutTag(ref, at: url)
                try ensureEnvironment(at: url)
                refreshInstalledVersion()
                try await updateLibraryLink()
                status = "Checked out \(ref). Reload om-ff in OpenMusic."
            } else {
                if classifyCopy(at: url) == .other, !confirmReplace(url) {
                    status = BetaTesterError.replaceDeclined.localizedDescription
                    return
                }
                try await installArchive(ref: ref, into: url, client: client)
                try ensureEnvironment(at: url)
                refreshInstalledVersion()
                try await updateLibraryLink()
                status = "Installed \(ref). Reload om-ff in OpenMusic."
            }
        } catch {
            status = error.localizedDescription
        }
    }

    private func performToggleServer() async {
        if server.startedByThisApp {
            stopServer()
            status = "Development server stopped."
            return
        }
        if serverOn {
            status = BetaTesterError.serverPortBusy.localizedDescription
            return
        }
        guard !copyPath.isEmpty else {
            status = "Choose a local folder first."
            return
        }
        busy = true
        defer { busy = false }
        do {
            let url = URL(fileURLWithPath: copyPath)
            try ensureEnvironment(at: url)
            try await server.start(copy: url)
            serverOn = true
            status = "Development server is running at http://127.0.0.1:8766/"
        } catch {
            status = error.localizedDescription
        }
    }

    private func installDefaultVersion(into url: URL) async throws {
        if tags.isEmpty {
            tags = (try? await client.listTags()) ?? []
        }
        let ref = tags.first?.name ?? "main"
        selectedTag = tags.first?.name
        stopServer()
        try await installArchive(ref: ref, into: url, client: client)
        try ensureEnvironment(at: url)
        refreshInstalledVersion()
        try await updateLibraryLink()
        status = "Installed \(ref)."
    }

    private func updateLibraryLink() async throws {
        guard !copyPath.isEmpty, !librariesPath.isEmpty else {
            return
        }
        let copy = URL(fileURLWithPath: copyPath)
        let libraries = URL(fileURLWithPath: librariesPath)
        guard isUsableFortissimoCopy(at: copy) else {
            return
        }
        if libraryLinkAction(from: copy, libraries: libraries) == .replaceExisting, !confirmReplaceLibrary(libraries) {
            status = "Left the existing om-ff library in place."
            return
        }
        try linkOmFF(from: copy, into: libraries)
    }

    private func ensureEnvironment(at url: URL) throws {
        guard let python = bundledPython() else {
            throw BetaTesterError.pythonMissing
        }
        try ensureVirtualenv(at: url, python: python)
    }

    private func refreshInstalledVersion() {
        let url = URL(fileURLWithPath: copyPath)
        switch classifyCopy(at: url) {
        case .clone:
            installedVersion = currentGitVersion(at: url)
        case .archive:
            installedVersion = readArchiveMarker(at: url) ?? "archive"
        default:
            installedVersion = "none"
        }
    }

    private func confirmReplaceLibrary(_ libraries: URL) -> Bool {
        let alert = NSAlert()
        alert.messageText = "Replace om-ff in the OpenMusic libraries folder?"
        alert.informativeText = "\(libraries.appendingPathComponent("om-ff").path) already exists. FFBetaTester will replace it with a link to the installed copy."
        alert.addButton(withTitle: "Replace")
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }

    private func confirmReplace(_ url: URL) -> Bool {
        let alert = NSAlert()
        alert.messageText = "Replace the contents of this folder?"
        alert.informativeText = "\(url.path) is not an empty folder or a fortissimo copy. FFBetaTester will replace its contents."
        alert.addButton(withTitle: "Replace")
        alert.addButton(withTitle: "Cancel")
        return alert.runModal() == .alertFirstButtonReturn
    }

    private func startPolling() {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let self else {
                    return
                }
                let healthy = await self.server.isHealthy()
                await MainActor.run {
                    self.serverOn = healthy
                }
                try? await Task.sleep(nanoseconds: 1_000_000_000)
            }
        }
    }
}
