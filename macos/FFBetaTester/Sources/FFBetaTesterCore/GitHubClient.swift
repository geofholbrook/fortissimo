import Foundation

public struct GitHubTag: Decodable, Equatable {
    public var name: String
}

public struct VersionTag: Identifiable, Equatable, Hashable {
    public var name: String
    public var message: String

    public var id: String { name }

    public init(name: String, message: String = "") {
        self.name = name
        self.message = message
    }
}

struct GitRef: Decodable {
    struct Object: Decodable {
        var type: String
        var url: String
    }

    var object: Object
}

struct AnnotatedTagObject: Decodable {
    var message: String
}

public struct GitHubClient {
    public var fetch: (URLRequest) async throws -> (Data, URLResponse)

    public init(fetch: @escaping (URLRequest) async throws -> (Data, URLResponse) = GitHubClient.defaultFetch) {
        self.fetch = fetch
    }

    public func listTags(progress: ProgressHandler = { _ in }) async throws -> [VersionTag] {
        progress("Fetching tags from remote repo…")
        let url = URL(string: "https://api.github.com/repos/\(fortissimoOwner)/\(fortissimoRepo)/tags")!
        let data = try await getJSON(url)
        let tags = try JSONDecoder().decode([GitHubTag].self, from: data)
        let names = sortedTagsNewestFirst(tags.map(\.name))
        if !names.isEmpty {
            progress("Found \(names.count) \(names.count == 1 ? "tag" : "tags"). Reading descriptions…")
        }
        var versions: [VersionTag] = []
        for (index, name) in names.enumerated() {
            progress("Reading description for \(name) (\(index + 1) of \(names.count))…")
            let message = (try? await annotatedMessage(for: name)) ?? ""
            versions.append(VersionTag(name: name, message: message))
        }
        return versions
    }

    public func annotatedMessage(for tag: String) async throws -> String {
        let encoded = tag.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? tag
        let refURL = URL(string: "https://api.github.com/repos/\(fortissimoOwner)/\(fortissimoRepo)/git/ref/tags/\(encoded)")!
        let ref = try JSONDecoder().decode(GitRef.self, from: try await getJSON(refURL))
        guard ref.object.type == "tag", let tagURL = URL(string: ref.object.url) else {
            return ""
        }
        let annotated = try JSONDecoder().decode(AnnotatedTagObject.self, from: try await getJSON(tagURL))
        return displayTagMessage(annotated.message, tag: tag)
    }

    private func getJSON(_ url: URL) async throws -> Data {
        var request = URLRequest(url: url)
        request.setValue("FFBetaTester", forHTTPHeaderField: "User-Agent")
        request.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        let (data, response) = try await fetch(request)
        try throwIfHTTPError(response, data: data)
        return data
    }

    /// Returns the size of the archive in bytes.
    public func downloadArchive(ref: String, to destination: URL) async throws -> Int {
        let encoded = ref.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? ref
        let path = ref == "main"
            ? "https://github.com/\(fortissimoOwner)/\(fortissimoRepo)/archive/refs/heads/main.tar.gz"
            : "https://github.com/\(fortissimoOwner)/\(fortissimoRepo)/archive/refs/tags/\(encoded).tar.gz"
        var request = URLRequest(url: URL(string: path)!)
        request.setValue("FFBetaTester", forHTTPHeaderField: "User-Agent")
        let (data, response) = try await fetch(request)
        try throwIfHTTPError(response, data: data)
        try data.write(to: destination)
        return data.count
    }

    public static func defaultFetch(_ request: URLRequest) async throws -> (Data, URLResponse) {
        try await URLSession.shared.data(for: request)
    }
}

public func displayTagMessage(_ message: String, tag: String) -> String {
    var lines = message
        .replacingOccurrences(of: "\r\n", with: "\n")
        .trimmingCharacters(in: .whitespacesAndNewlines)
        .split(separator: "\n", omittingEmptySubsequences: false)
        .map(String.init)
    if lines.first == tag {
        lines.removeFirst()
        while let first = lines.first, first.trimmingCharacters(in: .whitespaces).isEmpty {
            lines.removeFirst()
        }
    }
    return lines
        .map { $0.trimmingCharacters(in: .whitespaces) }
        .filter { !$0.isEmpty }
        .joined(separator: " ")
}

public func throwIfHTTPError(_ response: URLResponse, data: Data) throws {
    guard let http = response as? HTTPURLResponse else {
        return
    }
    guard (200..<300).contains(http.statusCode) else {
        let body = String(data: data, encoding: .utf8) ?? ""
        throw BetaTesterError.message("GitHub request failed (\(http.statusCode)): \(body)")
    }
}
