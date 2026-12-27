import Foundation

public func installArchive(
    ref: String,
    into destination: URL,
    client: GitHubClient,
    fileManager: FileManager = .default
) async throws {
    let work = fileManager.temporaryDirectory.appendingPathComponent("ff-beta-\(UUID().uuidString)")
    try fileManager.createDirectory(at: work, withIntermediateDirectories: true)
    defer { try? fileManager.removeItem(at: work) }

    let archive = work.appendingPathComponent("source.tar.gz")
    try await client.downloadArchive(ref: ref, to: archive)
    try runChecked("/usr/bin/tar", arguments: ["-xzf", archive.path, "-C", work.path])

    let extracted = try extractedRoot(in: work, ref: ref, fileManager: fileManager)
    if fileManager.fileExists(atPath: destination.path) {
        try fileManager.removeItem(at: destination)
    }
    try fileManager.createDirectory(at: destination.deletingLastPathComponent(), withIntermediateDirectories: true)
    try fileManager.moveItem(at: extracted, to: destination)
    try writeArchiveMarker(at: destination, version: ref)
}

public func extractedRoot(in work: URL, ref: String, fileManager: FileManager = .default) throws -> URL {
    let expected = work.appendingPathComponent(archiveRootName(for: ref))
    if fileManager.fileExists(atPath: expected.path) {
        return expected
    }
    let contents = try fileManager.contentsOfDirectory(at: work, includingPropertiesForKeys: [.isDirectoryKey])
        .filter { url in
            (try? url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory) == true
        }
    if contents.count == 1 {
        return contents[0]
    }
    throw BetaTesterError.message("The downloaded archive did not contain a fortissimo folder.")
}
