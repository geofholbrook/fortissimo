import Foundation

public func sortedTagsNewestFirst(_ tags: [String]) -> [String] {
    tags.sorted { left, right in
        compareVersions(left, right) == .orderedDescending
    }
}

public func compareVersions(_ left: String, _ right: String) -> ComparisonResult {
    let leftParts = versionParts(left)
    let rightParts = versionParts(right)
    if let leftParts, let rightParts {
        let count = max(leftParts.count, rightParts.count)
        for index in 0..<count {
            let leftValue = index < leftParts.count ? leftParts[index] : 0
            let rightValue = index < rightParts.count ? rightParts[index] : 0
            if leftValue != rightValue {
                return leftValue > rightValue ? .orderedDescending : .orderedAscending
            }
        }
        return .orderedSame
    }
    return left.localizedStandardCompare(right)
}

func versionParts(_ tag: String) -> [Int]? {
    let trimmed = tag.hasPrefix("v") ? String(tag.dropFirst()) : tag
    let pieces = trimmed.split(separator: ".", omittingEmptySubsequences: false)
    guard !pieces.isEmpty else {
        return nil
    }
    var parts: [Int] = []
    for piece in pieces {
        guard let value = Int(piece) else {
            return nil
        }
        parts.append(value)
    }
    return parts
}
