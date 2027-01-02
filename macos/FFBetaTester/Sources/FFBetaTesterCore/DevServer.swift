import Foundation

@MainActor
public final class DevServerController {
    public private(set) var process: Process?
    public var baseURL: URL
    private var output = OutputCollector(keepsAll: false)
    private var starting = false

    public init(baseURL: URL = defaultServerURL) {
        self.baseURL = baseURL
    }

    public var startedByThisApp: Bool {
        process?.isRunning == true
    }

    public func isHealthy() async -> Bool {
        var request = URLRequest(url: healthURL(base: baseURL))
        request.timeoutInterval = 0.4
        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            return isHealthyResponse(statusCode: status, body: data)
        } catch {
            return false
        }
    }

    public func start(copy: URL, progress: ProgressHandler = { _ in }) async throws {
        progress("Starting the development server…")
        starting = true
        defer { starting = false }
        if await isHealthy() {
            if startedByThisApp {
                return
            }
            throw BetaTesterError.serverPortBusy
        }
        let ff = venvFF(at: copy)
        guard FileManager.default.isExecutableFile(atPath: ff.path) else {
            throw BetaTesterError.message("The development server command was not found in \(ff.path). This version may predate ff serve.")
        }
        let process = Process()
        process.executableURL = ff
        process.arguments = ["serve"]
        process.currentDirectoryURL = copy
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = pipe
        try process.run()
        self.process = process
        // Keep reading: the server would block once the pipe filled up.
        let output = OutputCollector(keepsAll: false)
        self.output = output
        Thread.detachNewThread {
            output.drain(pipe.fileHandleForReading)
        }
        progress("Waiting for the server to answer at \(baseURL.host ?? ""):\(baseURL.port ?? 80)…")
        for _ in 0..<25 {
            if await isHealthy() {
                return
            }
            if !process.isRunning {
                self.process = nil
                throw BetaTesterError.message("The development server exited before it became ready. \(output.lastLine)")
            }
            try await Task.sleep(nanoseconds: 200_000_000)
        }
        await stopInBackground()
        throw BetaTesterError.message("The development server did not answer /health.")
    }

    /// Reports, once, that a server started by this app has exited by itself.
    /// The value is the last line the server printed.
    public func takeUnexpectedExit() -> String? {
        guard !starting, let process, !process.isRunning else {
            return nil
        }
        self.process = nil
        return output.lastLine
    }

    public func stopInBackground() async {
        guard let process else {
            return
        }
        self.process = nil
        _ = try? await runInBackground {
            if process.isRunning {
                process.terminate()
                process.waitUntilExit()
            }
        }
    }

    /// Blocks until the server has exited. Use this when the app quits.
    public func stop() {
        guard let process else {
            return
        }
        if process.isRunning {
            process.terminate()
            process.waitUntilExit()
        }
        self.process = nil
    }
}
