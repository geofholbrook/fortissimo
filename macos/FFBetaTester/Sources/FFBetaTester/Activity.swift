import Foundation

enum ActivityKind: String, CaseIterable {
    case source = "Source"
    case tags = "Tags"
    case python = "Python"
    case library = "om-ff"
    case server = "Server"

    var failurePrefix: String {
        switch self {
        case .source: return "Updating the source failed"
        case .tags: return "Could not fetch tags"
        case .python: return "Python setup failed"
        case .library: return "Copying om-ff failed"
        case .server: return "Development server failed"
        }
    }
}

/// One line in the activity area: a task in progress, or one that failed.
struct Activity: Identifiable, Equatable {
    var kind: ActivityKind
    var message: String
    var failed = false

    var id: ActivityKind { kind }
}

struct LogEntry: Identifiable, Equatable {
    var id: Int
    var date: Date
    var kind: ActivityKind
    var message: String
    var isError: Bool
}
