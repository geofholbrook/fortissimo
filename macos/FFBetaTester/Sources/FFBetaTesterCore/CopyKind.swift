import Foundation

public let fortissimoOwner = "geofholbrook"
public let fortissimoRepo = "fortissimo"
public let archiveMarkerName = ".ff-beta-install"

public enum CopyKind: Equatable {
    case missing
    case empty
    case clone
    case archive
    case other
}

public enum CopyAction: Equatable {
    case useClone
    case useArchive
    case installArchive
    case confirmReplaceThenInstall
}

public func classifyCopy(at url: URL, fileManager: FileManager = .default) -> CopyKind {
    var isDirectory: ObjCBool = false
    guard fileManager.fileExists(atPath: url.path, isDirectory: &isDirectory) else {
        return .missing
    }
    guard isDirectory.boolValue else {
        return .other
    }
    if isFortissimoClone(at: url, fileManager: fileManager) {
        return .clone
    }
    if isUsableFortissimoCopy(at: url, fileManager: fileManager) {
        return .archive
    }
    if isEmptyDirectory(url, fileManager: fileManager) {
        return .empty
    }
    return .other
}

public func actionForCopy(at url: URL, fileManager: FileManager = .default) -> CopyAction {
    switch classifyCopy(at: url, fileManager: fileManager) {
    case .clone:
        return .useClone
    case .archive:
        return .useArchive
    case .missing, .empty:
        return .installArchive
    case .other:
        return .confirmReplaceThenInstall
    }
}

public func isUsableFortissimoCopy(at url: URL, fileManager: FileManager = .default) -> Bool {
    let pyproject = url.appendingPathComponent("pyproject.toml")
    let package = url.appendingPathComponent("src/fortissimo")
    var isDirectory: ObjCBool = false
    return fileManager.fileExists(atPath: pyproject.path)
        && fileManager.fileExists(atPath: package.path, isDirectory: &isDirectory)
        && isDirectory.boolValue
}

public func isFortissimoClone(at url: URL, fileManager: FileManager = .default) -> Bool {
    guard isUsableFortissimoCopy(at: url, fileManager: fileManager) else {
        return false
    }
    let gitDir = url.appendingPathComponent(".git")
    guard fileManager.fileExists(atPath: gitDir.path) else {
        return false
    }
    guard let origin = try? gitOriginURL(at: url) else {
        return false
    }
    return originMatchesFortissimo(origin)
}

public func originMatchesFortissimo(_ origin: String) -> Bool {
    let trimmed = origin.trimmingCharacters(in: .whitespacesAndNewlines)
        .replacingOccurrences(of: ".git", with: "")
        .lowercased()
    return trimmed.hasSuffix("github.com/\(fortissimoOwner)/\(fortissimoRepo)")
        || trimmed.hasSuffix("github.com:\(fortissimoOwner)/\(fortissimoRepo)")
}

public func readArchiveMarker(at url: URL) -> String? {
    let marker = url.appendingPathComponent(archiveMarkerName)
    return try? String(contentsOf: marker, encoding: .utf8)
        .trimmingCharacters(in: .whitespacesAndNewlines)
}

public func writeArchiveMarker(at url: URL, version: String) throws {
    let marker = url.appendingPathComponent(archiveMarkerName)
    try version.write(to: marker, atomically: true, encoding: .utf8)
}

public func archiveRootName(for ref: String) -> String {
    let sanitized = ref.replacingOccurrences(of: "/", with: "-")
    return "\(fortissimoRepo)-\(sanitized)"
}

func isEmptyDirectory(_ url: URL, fileManager: FileManager) -> Bool {
    let contents = (try? fileManager.contentsOfDirectory(atPath: url.path)) ?? []
    return contents.filter { $0 != ".DS_Store" }.isEmpty
}
