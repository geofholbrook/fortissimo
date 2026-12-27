import Foundation

public let defaultServerURL = URL(string: "http://127.0.0.1:8766")!

public func isHealthyResponse(statusCode: Int, body: Data) -> Bool {
    guard statusCode == 200 else {
        return false
    }
    let text = String(data: body, encoding: .utf8)?
        .trimmingCharacters(in: .whitespacesAndNewlines)
    return text == "ok"
}

public func healthURL(base: URL = defaultServerURL) -> URL {
    base.appendingPathComponent("health")
}
