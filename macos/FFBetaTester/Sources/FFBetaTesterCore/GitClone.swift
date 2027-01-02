import Foundation

public func gitExecutable() throws -> String {
    if FileManager.default.isExecutableFile(atPath: "/usr/bin/git") {
        return "/usr/bin/git"
    }
    if let found = which("git") {
        return found
    }
    throw CommandError.missingExecutable("git")
}

public func gitOriginURL(at repo: URL) throws -> String {
    let git = try gitExecutable()
    let result = try runChecked(git, arguments: ["-C", repo.path, "remote", "get-url", "origin"])
    return result.stdout.trimmingCharacters(in: .whitespacesAndNewlines)
}

public func isDirtyWorkingTree(at repo: URL) throws -> Bool {
    let git = try gitExecutable()
    let result = try runChecked(git, arguments: ["-C", repo.path, "status", "--porcelain"])
    return !result.stdout.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
}

public func currentGitVersion(at repo: URL) -> String {
    guard let git = try? gitExecutable() else {
        return "unknown"
    }
    if let exact = try? runCommand(git, arguments: ["-C", repo.path, "describe", "--tags", "--exact-match"]) ,
       exact.status == 0 {
        return exact.stdout.trimmingCharacters(in: .whitespacesAndNewlines)
    }
    if let branch = try? runCommand(git, arguments: ["-C", repo.path, "rev-parse", "--abbrev-ref", "HEAD"]),
       branch.status == 0 {
        let name = branch.stdout.trimmingCharacters(in: .whitespacesAndNewlines)
        if name != "HEAD" {
            return name
        }
    }
    if let sha = try? runCommand(git, arguments: ["-C", repo.path, "rev-parse", "--short", "HEAD"]),
       sha.status == 0 {
        return sha.stdout.trimmingCharacters(in: .whitespacesAndNewlines)
    }
    return "unknown"
}

public func checkoutTag(_ tag: String, at repo: URL, progress: ProgressHandler = { _ in }) throws {
    progress("Checking for uncommitted changes…")
    if try isDirtyWorkingTree(at: repo) {
        throw BetaTesterError.dirtyWorkingTree
    }
    let git = try gitExecutable()
    progress("Fetching tags from origin…")
    try runChecked(git, arguments: ["-C", repo.path, "fetch", "--tags", "origin"])
    progress("Checking out \(tag)…")
    try runChecked(git, arguments: ["-C", repo.path, "checkout", "--detach", tag])
}

public enum BetaTesterError: Error, LocalizedError, Equatable {
    case dirtyWorkingTree
    case replaceDeclined
    case pythonMissing
    case serverPortBusy
    case message(String)

    public var errorDescription: String? {
        switch self {
        case .dirtyWorkingTree:
            return "The local clone has uncommitted changes. Commit or discard them before checking out a tag."
        case .replaceDeclined:
            return "The existing folder was left unchanged."
        case .pythonMissing:
            return "FFBetaTester could not find its bundled Python runtime."
        case .serverPortBusy:
            return "Port 8766 is already in use by another process."
        case .message(let text):
            return text
        }
    }
}
