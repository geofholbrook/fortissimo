import Foundation

public final class DevServerController {
    public private(set) var process: Process?
    public var baseURL: URL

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

    public func start(copy: URL) async throws {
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
        process.standardOutput = Pipe()
        process.standardError = Pipe()
        try process.run()
        self.process = process
        for _ in 0..<25 {
            if await isHealthy() {
                return
            }
            if !process.isRunning {
                throw BetaTesterError.message("The development server exited before it became ready.")
            }
            try await Task.sleep(nanoseconds: 200_000_000)
        }
        stop()
        throw BetaTesterError.message("The development server did not answer /health.")
    }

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
