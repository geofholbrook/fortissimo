import Foundation

public struct GitHubTag: Decodable, Equatable {
    public var name: String
}

public struct GitHubClient {
    public var fetch: (URLRequest) async throws -> (Data, URLResponse)

    public init(fetch: @escaping (URLRequest) async throws -> (Data, URLResponse) = GitHubClient.defaultFetch) {
        self.fetch = fetch
    }

    public func listTags() async throws -> [String] {
        let url = URL(string: "https://api.github.com/repos/\(fortissimoOwner)/\(fortissimoRepo)/tags")!
        var request = URLRequest(url: url)
        request.setValue("FFBetaTester", forHTTPHeaderField: "User-Agent")
        request.setValue("application/vnd.github+json", forHTTPHeaderField: "Accept")
        let (data, response) = try await fetch(request)
        try throwIfHTTPError(response, data: data)
        let tags = try JSONDecoder().decode([GitHubTag].self, from: data)
        return sortedTagsNewestFirst(tags.map(\.name))
    }

    public func downloadArchive(ref: String, to destination: URL) async throws {
        let encoded = ref.addingPercentEncoding(withAllowedCharacters: .urlPathAllowed) ?? ref
        let path = ref == "main"
            ? "https://github.com/\(fortissimoOwner)/\(fortissimoRepo)/archive/refs/heads/main.tar.gz"
            : "https://github.com/\(fortissimoOwner)/\(fortissimoRepo)/archive/refs/tags/\(encoded).tar.gz"
        var request = URLRequest(url: URL(string: path)!)
        request.setValue("FFBetaTester", forHTTPHeaderField: "User-Agent")
        let (data, response) = try await fetch(request)
        try throwIfHTTPError(response, data: data)
        try data.write(to: destination)
    }

    public static func defaultFetch(_ request: URLRequest) async throws -> (Data, URLResponse) {
        try await URLSession.shared.data(for: request)
    }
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
