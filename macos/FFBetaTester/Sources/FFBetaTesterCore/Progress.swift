import Foundation

/// Receives a short message, meant for the user, when a step begins.
public typealias ProgressHandler = @Sendable (String) -> Void

/// Runs blocking work on a background queue, so that the caller's actor stays free.
public func runInBackground<T>(_ work: @escaping @Sendable () throws -> T) async throws -> T {
    try await withCheckedThrowingContinuation { continuation in
        DispatchQueue.global(qos: .userInitiated).async {
            continuation.resume(with: Result(catching: work))
        }
    }
}

/// Collects process output and splits it into lines as it arrives.
final class OutputCollector: @unchecked Sendable {
    private let lock = NSLock()
    private let keepsAll: Bool
    private let onLine: ProgressHandler?
    private var all = Data()
    private var partial = Data()
    private var last = ""

    init(keepsAll: Bool = true, onLine: ProgressHandler? = nil) {
        self.keepsAll = keepsAll
        self.onLine = onLine
    }

    var text: String {
        lock.withLock { String(decoding: all, as: UTF8.self) }
    }

    var lastLine: String {
        lock.withLock { last }
    }

    /// Reads until the other end closes. Blocks the calling thread.
    func drain(_ handle: FileHandle) {
        while true {
            let data = handle.availableData
            if data.isEmpty {
                break
            }
            append(data)
        }
        append(Data("\n".utf8), isOutput: false)
    }

    private func append(_ data: Data, isOutput: Bool = true) {
        var lines: [String] = []
        lock.withLock {
            if keepsAll && isOutput {
                all.append(data)
            }
            partial.append(data)
            let pieces = partial.split(omittingEmptySubsequences: false) { $0 == 10 || $0 == 13 }
            partial = Data(pieces.last ?? Data())
            lines = pieces.dropLast()
                .map { String(decoding: $0, as: UTF8.self).trimmingCharacters(in: .whitespaces) }
                .filter { !$0.isEmpty }
            last = lines.last ?? last
        }
        if let onLine {
            lines.forEach(onLine)
        }
    }
}
