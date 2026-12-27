import Foundation
import FFBetaTesterCore

enum FFBetaTesterCheck {
    static func main() async {
        var failed = 0
        failed += check("sorts numeric tags newest first") {
            expectEqual(
                sortedTagsNewestFirst(["0.0.1", "0.0.3", "0.0.2", "0.0.10"]),
                ["0.0.10", "0.0.3", "0.0.2", "0.0.1"]
            )
        }
        failed += check("detects archive copies and replace prompts") {
            try checkCopyKinds()
        }
        failed += check("detects a fortissimo clone") {
            try checkCloneDetection()
        }
        failed += check("links om-ff into the libraries folder") {
            try checkLibraryLink()
        }
        failed += check("names GitHub archive folders") {
            expectEqual(archiveRootName(for: "main"), "fortissimo-main")
            expectEqual(archiveRootName(for: "0.0.3"), "fortissimo-0.0.3")
            expectEqual(archiveRootName(for: "release/1"), "fortissimo-release-1")
        }
        failed += check("parses health responses") {
            expect(isHealthyResponse(statusCode: 200, body: Data("ok".utf8)))
            expect(isHealthyResponse(statusCode: 200, body: Data("ok\n".utf8)))
            expect(!isHealthyResponse(statusCode: 200, body: Data("no".utf8)))
            expect(!isHealthyResponse(statusCode: 503, body: Data("ok".utf8)))
        }
        failed += check("refuses a dirty clone and checks out a clean tag") {
            try checkGitCheckout()
        }
        failed += check("strips the repeated tag name from an annotated message") {
            expectEqual(
                displayTagMessage("0.0.4\n\nFFBetaTester app for installing tagged versions.\n", tag: "0.0.4"),
                "FFBetaTester app for installing tagged versions."
            )
            expectEqual(displayTagMessage("plain note", tag: "0.0.4"), "plain note")
        }
        failed += await checkAsync("sorts decoded GitHub tag names and messages") {
            try await checkGitHubTags()
        }
        if failed > 0 {
            FileHandle.standardError.write(Data("\(failed) check(s) failed\n".utf8))
            exit(1)
        }
        print("all checks passed")
    }
}

await FFBetaTesterCheck.main()

func check(_ name: String, _ body: () throws -> Void) -> Int {
    do {
        try body()
        print("ok  \(name)")
        return 0
    } catch {
        print("fail  \(name): \(error)")
        return 1
    }
}

func checkAsync(_ name: String, _ body: () async throws -> Void) async -> Int {
    do {
        try await body()
        print("ok  \(name)")
        return 0
    } catch {
        print("fail  \(name): \(error)")
        return 1
    }
}

func checkCopyKinds() throws {
    let root = try makeTempDir()
    defer { try? FileManager.default.removeItem(at: root) }

    expectEqual(classifyCopy(at: root.appendingPathComponent("missing")), .missing)
    expectEqual(actionForCopy(at: root.appendingPathComponent("missing")), .installArchive)

    let empty = root.appendingPathComponent("empty")
    try FileManager.default.createDirectory(at: empty, withIntermediateDirectories: true)
    expectEqual(classifyCopy(at: empty), .empty)

    let other = root.appendingPathComponent("other")
    try FileManager.default.createDirectory(at: other, withIntermediateDirectories: true)
    try "notes".write(to: other.appendingPathComponent("readme.txt"), atomically: true, encoding: .utf8)
    expectEqual(classifyCopy(at: other), .other)
    expectEqual(actionForCopy(at: other), .confirmReplaceThenInstall)

    let archive = root.appendingPathComponent("archive")
    try makeUsableCopy(at: archive)
    expectEqual(classifyCopy(at: archive), .archive)
    expectEqual(actionForCopy(at: archive), .useArchive)
}

func checkCloneDetection() throws {
    let root = try makeTempDir()
    defer { try? FileManager.default.removeItem(at: root) }
    let clone = root.appendingPathComponent("clone")
    try makeUsableCopy(at: clone)
    try runChecked("/usr/bin/git", arguments: ["init"], currentDirectory: clone)
    try runChecked(
        "/usr/bin/git",
        arguments: ["remote", "add", "origin", "https://github.com/geofholbrook/fortissimo.git"],
        currentDirectory: clone
    )
    expectEqual(classifyCopy(at: clone), .clone)
    expectEqual(actionForCopy(at: clone), .useClone)
    expect(originMatchesFortissimo("git@github.com:geofholbrook/fortissimo.git"))
}

func checkLibraryLink() throws {
    let root = try makeTempDir()
    defer { try? FileManager.default.removeItem(at: root) }
    let copy = root.appendingPathComponent("copy")
    let libraries = root.appendingPathComponent("Libraries")
    try makeUsableCopy(at: copy)
    try FileManager.default.createDirectory(at: copy.appendingPathComponent("om-ff"), withIntermediateDirectories: true)
    expectEqual(libraryLinkAction(from: copy, libraries: libraries), .create)
    try linkOmFF(from: copy, into: libraries)
    expectEqual(libraryLinkAction(from: copy, libraries: libraries), .alreadyLinked)
    let dest = libraries.appendingPathComponent("om-ff")
    try FileManager.default.removeItem(at: dest)
    try FileManager.default.createDirectory(at: dest, withIntermediateDirectories: true)
    expectEqual(libraryLinkAction(from: copy, libraries: libraries), .replaceExisting)
    expect(defaultOpenMusicLibrariesURL().path.hasSuffix("/OM/Libraries"))
    expect(applicationSupportFortissimoURL().path.hasSuffix("/Application Support/fortissimo"))
}

func checkGitCheckout() throws {
    let root = try makeTempDir()
    defer { try? FileManager.default.removeItem(at: root) }
    let remote = root.appendingPathComponent("remote.git")
    let clone = root.appendingPathComponent("clone")
    try FileManager.default.createDirectory(at: remote, withIntermediateDirectories: true)
    try runChecked("/usr/bin/git", arguments: ["init", "--bare"], currentDirectory: remote)

    let seed = root.appendingPathComponent("seed")
    try makeUsableCopy(at: seed)
    try runChecked("/usr/bin/git", arguments: ["init"], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["config", "user.email", "beta@example.com"], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["config", "user.name", "Beta"], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["add", "."], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["commit", "-m", "seed"], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["tag", "0.0.1"], currentDirectory: seed)
    try "later".write(to: seed.appendingPathComponent("later.txt"), atomically: true, encoding: .utf8)
    try runChecked("/usr/bin/git", arguments: ["add", "."], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["commit", "-m", "later"], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["remote", "add", "origin", remote.path], currentDirectory: seed)
    try runChecked("/usr/bin/git", arguments: ["push", "origin", "HEAD", "--tags"], currentDirectory: seed)

    try runChecked("/usr/bin/git", arguments: ["clone", remote.path, clone.path])
    try "dirty".write(to: clone.appendingPathComponent("dirty.txt"), atomically: true, encoding: .utf8)
    expect(try isDirtyWorkingTree(at: clone))
    do {
        try checkoutTag("0.0.1", at: clone)
        throw CheckError("dirty checkout should have failed")
    } catch BetaTesterError.dirtyWorkingTree {
        // expected
    }

    try FileManager.default.removeItem(at: clone.appendingPathComponent("dirty.txt"))
    try checkoutTag("0.0.1", at: clone)
    expectEqual(currentGitVersion(at: clone), "0.0.1")
    expect(!FileManager.default.fileExists(atPath: clone.appendingPathComponent("later.txt").path))
}

func checkGitHubTags() async throws {
    let client = GitHubClient { request in
        expectEqual(request.value(forHTTPHeaderField: "User-Agent"), "FFBetaTester")
        let path = request.url!.path
        let data: Data
        if path.hasSuffix("/tags") {
            data = Data(#"[{"name":"0.0.1"},{"name":"0.0.3"},{"name":"0.0.2"}]"#.utf8)
        } else if path.contains("/git/ref/tags/") {
            let name = request.url!.lastPathComponent
            if name == "0.0.2" {
                data = Data(#"{"object":{"type":"commit","url":"https://example.test/commit"}}"#.utf8)
            } else {
                data = Data(#"{"object":{"type":"tag","url":"https://example.test/git/tags/\#(name)"}}"#.utf8)
            }
        } else if path.contains("/git/tags/") {
            let name = request.url!.lastPathComponent
            data = Data(#"{"message":"\#(name)\n\nNotes for \#(name)\n"}"#.utf8)
        } else {
            throw CheckError("unexpected GitHub URL \(request.url!)")
        }
        let response = HTTPURLResponse(
            url: request.url!,
            statusCode: 200,
            httpVersion: nil,
            headerFields: nil
        )!
        return (data, response)
    }
    let tags = try await client.listTags()
    expectEqual(tags.map(\.name), ["0.0.3", "0.0.2", "0.0.1"])
    expectEqual(tags.map(\.message), ["Notes for 0.0.3", "", "Notes for 0.0.1"])
}

func makeTempDir() throws -> URL {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent("ff-beta-tests-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
}

func makeUsableCopy(at url: URL) throws {
    try FileManager.default.createDirectory(
        at: url.appendingPathComponent("src/fortissimo"),
        withIntermediateDirectories: true
    )
    try "name = \"fortissimo\"\n".write(
        to: url.appendingPathComponent("pyproject.toml"),
        atomically: true,
        encoding: .utf8
    )
}

func expect(_ condition: Bool, _ message: String = "expectation failed") {
    if !condition {
        fatalError(message)
    }
}

func expectEqual<T: Equatable>(_ left: T, _ right: T) {
    if left != right {
        fatalError("\(left) != \(right)")
    }
}

struct CheckError: Error, CustomStringConvertible {
    var description: String
    init(_ description: String) {
        self.description = description
    }
}
