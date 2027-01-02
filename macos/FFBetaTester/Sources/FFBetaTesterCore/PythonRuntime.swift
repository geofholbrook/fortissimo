import Foundation

public func currentMacArch() -> String {
    var system = utsname()
    uname(&system)
    let machine = withUnsafePointer(to: &system.machine) { pointer in
        pointer.withMemoryRebound(to: CChar.self, capacity: 1) { String(cString: $0) }
    }
    if machine == "arm64" || machine == "aarch64" {
        return "arm64"
    }
    return "x86_64"
}

public func bundledPython(resourceRoot: URL? = Bundle.main.resourceURL) -> URL? {
    let arch = currentMacArch()
    var candidates: [URL] = []
    if let env = ProcessInfo.processInfo.environment["FFBETA_PYTHON"], !env.isEmpty {
        candidates.append(URL(fileURLWithPath: env))
    }
    if let resourceRoot {
        candidates.append(resourceRoot.appendingPathComponent("python-\(arch)/bin/python3"))
        candidates.append(resourceRoot.appendingPathComponent("python/bin/python3"))
    }
    let executable = URL(fileURLWithPath: CommandLine.arguments[0]).deletingLastPathComponent()
    candidates.append(executable.appendingPathComponent("python-\(arch)/bin/python3"))
    candidates.append(
        executable
            .deletingLastPathComponent()
            .appendingPathComponent("Resources/python-\(arch)/bin/python3")
    )
    for candidate in candidates where FileManager.default.isExecutableFile(atPath: candidate.path) {
        return candidate
    }
    return nil
}

public func ensureVirtualenv(at copy: URL, python: URL, progress: @escaping ProgressHandler = { _ in }) throws {
    let venv = copy.appendingPathComponent(".venv")
    let venvPython = venv.appendingPathComponent("bin/python")
    if !FileManager.default.isExecutableFile(atPath: venvPython.path) {
        progress("Creating the Python environment…")
        try runChecked(python.path, arguments: ["-m", "venv", venv.path], currentDirectory: copy)
    }
    progress("Installing Python packages. This can take a few minutes the first time…")
    try runChecked(
        venvPython.path,
        arguments: ["-m", "pip", "install", "-e", "."],
        currentDirectory: copy,
        onLine: { progress("pip: \($0)") }
    )
}

public func venvFF(at copy: URL) -> URL {
    copy.appendingPathComponent(".venv/bin/ff")
}
