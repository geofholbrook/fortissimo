import Foundation

public enum LibraryCopyAction: Equatable {
    /// Nothing is there yet.
    case create
    /// A link to this app's own source copy, left by earlier versions of the app.
    case replaceOwnLink
    /// A copy made by this app, of another version.
    case replaceOwnCopy
    /// A copy made by this app, of the same version.
    case upToDate
    /// Something this app did not put there.
    case confirmReplace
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

public func displayPath(_ url: URL) -> String {
    (url.path as NSString).abbreviatingWithTildeInPath
}

public func libraryCopyAction(
    from copy: URL,
    libraries: URL,
    version: String,
    fileManager: FileManager = .default
) -> LibraryCopyAction {
    let dest = libraries.appendingPathComponent("om-ff")
    if let destination = try? fileManager.destinationOfSymbolicLink(atPath: dest.path) {
        let linked = URL(fileURLWithPath: destination, relativeTo: libraries).standardizedFileURL
        let expected = copy.appendingPathComponent("om-ff").standardizedFileURL
        return linked.path == expected.path ? .replaceOwnLink : .confirmReplace
    }
    guard fileManager.fileExists(atPath: dest.path) else {
        return .create
    }
    guard let installed = readArchiveMarker(at: dest) else {
        return .confirmReplace
    }
    return installed == version ? .upToDate : .replaceOwnCopy
}

/// Copies om-ff into the libraries folder, replacing whatever is there.
/// The existing library is only removed once the new copy is complete.
public func copyOmFF(
    from copy: URL,
    into libraries: URL,
    version: String,
    fileManager: FileManager = .default,
    progress: ProgressHandler = { _ in }
) throws {
    let source = copy.appendingPathComponent("om-ff")
    var isDirectory: ObjCBool = false
    guard fileManager.fileExists(atPath: source.path, isDirectory: &isDirectory), isDirectory.boolValue else {
        throw BetaTesterError.message("This version does not contain om-ff.")
    }
    progress("Copying om-ff to \(displayPath(libraries))…")
    try fileManager.createDirectory(at: libraries, withIntermediateDirectories: true)

    let dest = libraries.appendingPathComponent("om-ff")
    let id = UUID().uuidString
    let staged = libraries.appendingPathComponent(".om-ff-new-\(id)")
    let previous = libraries.appendingPathComponent(".om-ff-old-\(id)")
    defer { try? fileManager.removeItem(at: staged) }
    try copyLibraryFolder(from: source, to: staged, fileManager: fileManager)
    try writeArchiveMarker(at: staged, version: version)

    // Moving and removing act on a symbolic link itself, never on its target.
    let isLink = (try? fileManager.destinationOfSymbolicLink(atPath: dest.path)) != nil
    let hasPrevious = isLink || fileManager.fileExists(atPath: dest.path)
    if hasPrevious {
        try fileManager.moveItem(at: dest, to: previous)
    }
    do {
        try fileManager.moveItem(at: staged, to: dest)
    } catch {
        if hasPrevious {
            try? fileManager.moveItem(at: previous, to: dest)
        }
        throw error
    }
    if hasPrevious {
        try fileManager.removeItem(at: previous)
    }
}

private func copyLibraryFolder(from source: URL, to dest: URL, fileManager: FileManager) throws {
    try fileManager.createDirectory(at: dest, withIntermediateDirectories: true)
    for name in try fileManager.contentsOfDirectory(atPath: source.path) {
        if name == ".DS_Store" || name.hasSuffix("fasl") {
            continue
        }
        let item = source.appendingPathComponent(name)
        let values = try item.resourceValues(forKeys: [.isDirectoryKey])
        let target = dest.appendingPathComponent(name)
        if values.isDirectory == true {
            try copyLibraryFolder(from: item, to: target, fileManager: fileManager)
        } else {
            try fileManager.copyItem(at: item, to: target)
        }
    }
}
