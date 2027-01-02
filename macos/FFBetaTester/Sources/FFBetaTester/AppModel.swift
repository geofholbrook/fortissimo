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
    @Published private(set) var isClone = false
    @Published private(set) var activities: [Activity] = []
    @Published private(set) var log: [LogEntry] = []
    /// True while the source, the Python environment, om-ff, or the server is changing.
    @Published private(set) var busy = false

    private enum LibraryOutcome {
        case done
        case declined
        case failed
    }

    private let librariesKey = "FFBetaTester.librariesPath"
    private let client = GitHubClient()
    private let server = DevServerController()
    private var pollTask: Task<Void, Never>?
    private var tagTask: Task<Void, Never>?
    private var started = false

    private var copyURL: URL { URL(fileURLWithPath: copyPath) }
    private var librariesURL: URL { URL(fileURLWithPath: librariesPath) }

    var actionTitle: String {
        isClone ? "Check Out" : "Install"
    }

    var refreshingTags: Bool {
        isRunning(.tags)
    }

    // MARK: - User actions

    func onAppear() {
        guard !started else {
            return
        }
        started = true
        copyPath = applicationSupportFortissimoURL().path
        if let saved = UserDefaults.standard.string(forKey: librariesKey), !saved.isEmpty {
            librariesPath = saved
        } else {
            librariesPath = defaultOpenMusicLibrariesURL().path
            UserDefaults.standard.set(librariesPath, forKey: librariesKey)
        }
        startPolling()
        runExclusively { await self.prepareSource() }
        Task { await refreshTags() }
    }

    func chooseLibraries() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.prompt = "Choose"
        panel.message = "Choose the folder where OpenMusic keeps libraries."
        panel.directoryURL = librariesURL
        guard panel.runModal() == .OK, let url = panel.url else {
            return
        }
        librariesPath = url.path
        UserDefaults.standard.set(librariesPath, forKey: librariesKey)
        runExclusively {
            if isUsableFortissimoCopy(at: self.copyURL) {
                await self.updateLibrary(force: false)
            }
        }
    }

    /// Callers that arrive during a refresh wait for that one.
    func refreshTags() async {
        if let tagTask {
            await tagTask.value
            return
        }
        let task = Task { await loadTags() }
        tagTask = task
        await task.value
        tagTask = nil
    }

    func installOrCheckout() {
        runExclusively {
            let ref = self.selectedTag ?? self.tags.first?.name ?? "main"
            await self.install(ref: ref)
        }
    }

    func toggleServer() {
        runExclusively { await self.performToggleServer() }
    }

    /// Blocks until the server has exited, for use when the app quits.
    func stopServerNow() {
        server.stop()
    }

    // MARK: - Workflows

    private func runExclusively(_ work: @escaping () async -> Void) {
        guard !busy else {
            return
        }
        busy = true
        Task {
            await work()
            busy = false
        }
    }

    private func loadTags() async {
        await runActivity(.tags) { progress in
            self.tags = try await self.client.listTags(progress: progress)
            if self.selectedTag == nil {
                self.selectedTag = self.tags.first?.name
            }
            guard let latest = self.tags.first else {
                return "No tags are published yet. Install will use main."
            }
            return "Tags updated. Latest version is \(latest.name)."
        }
    }

    private func prepareSource() async {
        let url = copyURL
        var action = CopyAction.installArchive
        let checked = await runActivity(.source) { progress in
            progress("Checking the installed copy of fortissimo…")
            action = try await runInBackground { actionForCopy(at: url) }
            switch action {
            case .useClone, .useArchive:
                await self.refreshInstalledVersion()
                return "Found fortissimo \(self.installedVersion)."
            case .installArchive:
                return "No installed copy found. Installing the latest version…"
            case .confirmReplaceThenInstall:
                return "\(displayPath(url)) is not a fortissimo copy."
            }
        }
        guard checked else {
            return
        }
        switch action {
        case .useClone, .useArchive:
            // A branch name does not identify the contents of a clone, so copy again.
            if await updateLibrary(force: action == .useClone) != .failed {
                report(.source, "Ready. fortissimo \(installedVersion) is installed.")
            }
        case .installArchive, .confirmReplaceThenInstall:
            if tags.isEmpty {
                await refreshTags()
            }
            await install(ref: tags.first?.name ?? "main")
        }
    }

    private func install(ref: String) async {
        let url = copyURL
        let kind = (try? await runInBackground { classifyCopy(at: url) }) ?? .other
        if kind == .other, await !confirmReplaceSource(url) {
            report(.source, BetaTesterError.replaceDeclined.localizedDescription)
            return
        }
        if server.startedByThisApp {
            await stopServer()
        }
        let client = self.client
        let updated = await runActivity(.source) { progress in
            if kind == .clone {
                try await runInBackground { try checkoutTag(ref, at: url, progress: progress) }
            } else {
                try await installArchive(ref: ref, into: url, client: client, progress: progress)
            }
            return "The source is now at \(ref)."
        }
        await refreshInstalledVersion()
        guard updated else {
            return
        }

        async let python = ensureEnvironment()
        async let library = updateLibrary(force: true)
        let (pythonReady, libraryOutcome) = await (python, library)

        let verb = kind == .clone ? "Checked out" : "Installed"
        var problems: [String] = []
        if !pythonReady {
            problems.append("Python setup failed")
        }
        if libraryOutcome == .failed {
            problems.append("om-ff was not copied")
        }
        if !problems.isEmpty {
            report(.source, "\(verb) \(ref), but \(problems.joined(separator: " and ")).", isError: true)
        } else if libraryOutcome == .declined {
            report(.source, "\(verb) \(ref). The existing om-ff library was not replaced.")
        } else {
            report(.source, "\(verb) \(ref). Reload om-ff in OpenMusic.")
        }
    }

    @discardableResult
    private func updateLibrary(force: Bool) async -> LibraryOutcome {
        let copy = copyURL
        let libraries = librariesURL
        let version = installedVersion
        var outcome = LibraryOutcome.done
        let succeeded = await runActivity(.library) { progress in
            progress("Checking om-ff in \(displayPath(libraries))…")
            let action = try await runInBackground {
                libraryCopyAction(from: copy, libraries: libraries, version: version)
            }
            switch action {
            case .upToDate where !force:
                return "om-ff \(version) is already up to date."
            case .confirmReplace:
                progress("Waiting for confirmation to replace om-ff…")
                guard await self.confirmReplaceLibrary(libraries) else {
                    outcome = .declined
                    return "Left the existing om-ff library in place."
                }
            case .replaceOwnLink:
                progress("Replacing the old om-ff link with a real copy…")
            case .create, .replaceOwnCopy, .upToDate:
                break
            }
            try await runInBackground {
                try copyOmFF(from: copy, into: libraries, version: version, progress: progress)
            }
            return "Copied om-ff \(version) to \(displayPath(libraries.appendingPathComponent("om-ff")))."
        }
        return succeeded ? outcome : .failed
    }

    private func ensureEnvironment() async -> Bool {
        let url = copyURL
        return await runActivity(.python) { progress in
            progress("Checking the Python environment…")
            try await runInBackground {
                guard let python = bundledPython() else {
                    throw BetaTesterError.pythonMissing
                }
                try ensureVirtualenv(at: url, python: python, progress: progress)
            }
            return "Python environment is ready."
        }
    }

    private func performToggleServer() async {
        if server.startedByThisApp {
            await stopServer()
            return
        }
        if serverOn {
            fail(.server, BetaTesterError.serverPortBusy.localizedDescription)
            return
        }
        guard await ensureEnvironment() else {
            return
        }
        let url = copyURL
        await runActivity(.server) { progress in
            try await self.server.start(copy: url, progress: progress)
            self.serverOn = true
            return "Development server is running at \(self.server.baseURL.absoluteString)/."
        }
    }

    private func stopServer() async {
        await runActivity(.server) { progress in
            progress("Stopping the development server…")
            await self.server.stopInBackground()
            self.serverOn = false
            return "Development server stopped."
        }
    }

    private func refreshInstalledVersion() async {
        let url = copyURL
        let found = try? await runInBackground { () -> (Bool, String) in
            switch classifyCopy(at: url) {
            case .clone:
                return (true, currentGitVersion(at: url))
            case .archive:
                return (false, readArchiveMarker(at: url) ?? "archive")
            default:
                return (false, "none")
            }
        }
        (isClone, installedVersion) = found ?? (false, "none")
    }

    private func startPolling() {
        pollTask?.cancel()
        pollTask = Task { [weak self] in
            while !Task.isCancelled {
                guard let self else {
                    return
                }
                self.serverOn = await self.server.isHealthy()
                if let lastLine = self.server.takeUnexpectedExit() {
                    let detail = lastLine.isEmpty ? "." : ": \(lastLine)"
                    self.fail(.server, "The development server stopped unexpectedly\(detail)")
                }
                try? await Task.sleep(nanoseconds: 1_000_000_000)
            }
        }
    }

    // MARK: - Activities

    private func isRunning(_ kind: ActivityKind) -> Bool {
        activities.contains { $0.kind == kind && !$0.failed }
    }

    /// Shows a line for the task while `body` runs, then logs the message it returns.
    /// Returns false if the task failed; the error is already reported.
    @discardableResult
    private func runActivity(
        _ kind: ActivityKind,
        _ body: @escaping @MainActor (@escaping ProgressHandler) async throws -> String
    ) async -> Bool {
        guard !isRunning(kind) else {
            return false
        }
        activities.removeAll { $0.kind == kind }
        // The stream keeps messages from background threads in order.
        let (messages, continuation) = AsyncStream.makeStream(of: String.self)
        let reader = Task {
            for await message in messages {
                show(Activity(kind: kind, message: message))
                addToLog(kind, message, isError: false)
            }
        }
        let result: Result<String, Error>
        do {
            result = .success(try await body { continuation.yield($0) })
        } catch {
            result = .failure(error)
        }
        continuation.finish()
        await reader.value

        switch result {
        case .success(let message):
            activities.removeAll { $0.kind == kind }
            addToLog(kind, message, isError: false)
            return true
        case .failure(let error):
            fail(kind, "\(kind.failurePrefix): \(error.localizedDescription)")
            return false
        }
    }

    private func show(_ activity: Activity) {
        if let index = activities.firstIndex(where: { $0.kind == activity.kind }) {
            activities[index] = activity
        } else {
            activities.append(activity)
        }
    }

    private func fail(_ kind: ActivityKind, _ message: String) {
        show(Activity(kind: kind, message: message, failed: true))
        addToLog(kind, message, isError: true)
    }

    private func report(_ kind: ActivityKind, _ message: String, isError: Bool = false) {
        addToLog(kind, message, isError: isError)
    }

    private func addToLog(_ kind: ActivityKind, _ message: String, isError: Bool) {
        log.append(LogEntry(id: log.count, date: Date(), kind: kind, message: message, isError: isError))
    }

    // MARK: - Confirmation

    private func confirmReplaceLibrary(_ libraries: URL) async -> Bool {
        await confirm(
            "Replace om-ff in the OpenMusic libraries folder?",
            "\(libraries.appendingPathComponent("om-ff").path) already exists. FFBetaTester will replace it with a copy of the installed version."
        )
    }

    private func confirmReplaceSource(_ url: URL) async -> Bool {
        await confirm(
            "Replace the contents of this folder?",
            "\(url.path) is not an empty folder or a fortissimo copy. FFBetaTester will replace its contents."
        )
    }

    /// Uses a sheet, because a modal alert would stop the other activity lines from updating.
    private func confirm(_ title: String, _ detail: String) async -> Bool {
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = detail
        alert.addButton(withTitle: "Replace")
        alert.addButton(withTitle: "Cancel")
        guard let window = NSApp.windows.first(where: { $0.isVisible && $0.canBecomeMain }) else {
            return alert.runModal() == .alertFirstButtonReturn
        }
        return await alert.beginSheetModal(for: window) == .alertFirstButtonReturn
    }
}
