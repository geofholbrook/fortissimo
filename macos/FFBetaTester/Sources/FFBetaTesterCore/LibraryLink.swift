import Foundation

public enum LibraryLinkAction: Equatable {
    case alreadyLinked
    case create
    case replaceExisting
}

public func applicationSupportFortissimoURL(fileManager: FileManager = .default) -> URL {
    let base = fileManager.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
    return base.appendingPathComponent("fortissimo", isDirectory: true)
}

public func defaultOpenMusicLibrariesURL() -> URL {
    FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("OM", isDirectory: true)
        .appendingPathComponent("Libraries", isDirectory: true)
}

public func libraryLinkAction(from copy: URL, libraries: URL, fileManager: FileManager = .default) -> LibraryLinkAction {
    let dest = libraries.appendingPathComponent("om-ff")
    if let destination = try? fileManager.destinationOfSymbolicLink(atPath: dest.path) {
        let linked = URL(fileURLWithPath: destination, relativeTo: dest.deletingLastPathComponent()).standardizedFileURL
        let expected = copy.appendingPathComponent("om-ff").standardizedFileURL
        return linked.path == expected.path ? .alreadyLinked : .replaceExisting
    }
    if fileManager.fileExists(atPath: dest.path) {
        return .replaceExisting
    }
    return .create
}

public func linkOmFF(from copy: URL, into libraries: URL, fileManager: FileManager = .default) throws {
    let source = copy.appendingPathComponent("om-ff")
    var isDirectory: ObjCBool = false
    guard fileManager.fileExists(atPath: source.path, isDirectory: &isDirectory), isDirectory.boolValue else {
        throw BetaTesterError.message("This version does not contain om-ff.")
    }
    try fileManager.createDirectory(at: libraries, withIntermediateDirectories: true)
    let dest = libraries.appendingPathComponent("om-ff")
    if (try? fileManager.destinationOfSymbolicLink(atPath: dest.path)) != nil || fileManager.fileExists(atPath: dest.path) {
        try fileManager.removeItem(at: dest)
    }
    try fileManager.createSymbolicLink(at: dest, withDestinationURL: source)
}
