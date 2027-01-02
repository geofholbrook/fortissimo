import SwiftUI

/// One line for each running or failed task, or the latest result when there are none.
struct ActivityArea: View {
    var activities: [Activity]
    var latest: LogEntry?

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if activities.isEmpty {
                Text(latest?.message ?? " ")
                    .foregroundStyle(latest?.isError == true ? Color.red : Color.secondary)
                    .textSelection(.enabled)
            }
            ForEach(activities) { activity in
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    icon(for: activity)
                        .frame(width: 16)
                    Text(activity.kind.rawValue)
                        .fontWeight(.medium)
                        .frame(width: 56, alignment: .leading)
                    Text(activity.message)
                        .foregroundStyle(activity.failed ? Color.red : Color.secondary)
                        .lineLimit(activity.failed ? 3 : 1)
                        .truncationMode(.middle)
                        .textSelection(.enabled)
                }
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    @ViewBuilder
    private func icon(for activity: Activity) -> some View {
        if activity.failed {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(.red)
        } else {
            ProgressView()
                .controlSize(.small)
        }
    }
}

struct ActivityLog: View {
    var entries: [LogEntry]

    private static let timeFormat: DateFormatter = {
        let formatter = DateFormatter()
        formatter.dateFormat = "HH:mm:ss"
        return formatter
    }()

    var body: some View {
        VStack(alignment: .leading) {
            Text("Activity")
                .font(.headline)
            ScrollViewReader { proxy in
                ScrollView {
                    // A single Text, so that a selection can span several lines.
                    Text(text)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(8)
                        .id("log")
                }
                .onChange(of: entries.count) { _ in
                    proxy.scrollTo("log", anchor: .bottom)
                }
            }
            .frame(minHeight: 120)
            .background(Color(nsColor: .textBackgroundColor))
            .border(Color(nsColor: .separatorColor))
        }
    }

    private var text: AttributedString {
        var result = AttributedString()
        for entry in entries {
            let time = Self.timeFormat.string(from: entry.date)
            let kind = entry.kind.rawValue.padding(toLength: 7, withPad: " ", startingAt: 0)
            var line = AttributedString("\(time)  \(kind) \(entry.message)")
            if entry.isError {
                line.foregroundColor = .red
            }
            if entry.id > 0 {
                result += AttributedString("\n")
            }
            result += line
        }
        return result
    }
}
