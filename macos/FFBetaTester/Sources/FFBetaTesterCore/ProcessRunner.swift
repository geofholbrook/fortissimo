import Foundation

public struct CommandResult: Equatable {
    public var status: Int32
    public var stdout: String
    public var stderr: String

    public init(status: Int32, stdout: String, stderr: String) {
        self.status = status
        self.stdout = stdout
        self.stderr = stderr
    }
}

public enum CommandError: Error, LocalizedError {
    case failed(command: String, result: CommandResult)
    case missingExecutable(String)

    public var errorDescription: String? {
        switch self {
        case .failed(let command, let result):
            let detail = result.stderr.isEmpty ? result.stdout : result.stderr
            return "\(command) failed (\(result.status)): \(detail.trimmingCharacters(in: .whitespacesAndNewlines))"
        case .missingExecutable(let name):
            return "\(name) was not found"
        }
    }
}

@discardableResult
public func runCommand(
    _ executable: String,
    arguments: [String],
    currentDirectory: URL? = nil,
    environment: [String: String]? = nil,
    onLine: ProgressHandler? = nil
) throws -> CommandResult {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: executable)
    process.arguments = arguments
    if let currentDirectory {
        process.currentDirectoryURL = currentDirectory
    }
    if let environment {
        process.environment = environment
    }
    let stdout = Pipe()
    let stderr = Pipe()
    process.standardOutput = stdout
    process.standardError = stderr
    try process.run()
    // Read while the process runs: it would block once a pipe filled up.
    let output = OutputCollector(onLine: onLine)
    let errors = OutputCollector(onLine: onLine)
    let readers = DispatchGroup()
    for (pipe, collector) in [(stdout, output), (stderr, errors)] {
        readers.enter()
        Thread.detachNewThread {
            collector.drain(pipe.fileHandleForReading)
            readers.leave()
        }
    }
    readers.wait()
    process.waitUntilExit()
    let result = CommandResult(
        status: process.terminationStatus,
        stdout: output.text,
        stderr: errors.text
    )
    return result
}

@discardableResult
public func runChecked(
    _ executable: String,
    arguments: [String],
    currentDirectory: URL? = nil,
    onLine: ProgressHandler? = nil
) throws -> CommandResult {
    let result = try runCommand(executable, arguments: arguments, currentDirectory: currentDirectory, onLine: onLine)
    if result.status != 0 {
        throw CommandError.failed(command: ([executable] + arguments).joined(separator: " "), result: result)
    }
    return result
}

public func which(_ name: String) -> String? {
    let result = try? runCommand("/usr/bin/which", arguments: [name])
    let path = result?.stdout.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    return (result?.status == 0 && !path.isEmpty) ? path : nil
}
