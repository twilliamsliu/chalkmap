import Foundation

/// The editor's local server as a child of this application: started with it, stopped with it.
///
/// The server prints one line, "chalkmap-editor ready PORT TOKEN", when it listens, and stops when its standard
/// input closes. So it also stops if this application crashes, with nothing left running behind.
///
/// The token is the server's secret for this run (editor/host.py): every request of its API must carry it. It
/// comes over the pipe and nowhere else, so no other program learns it; the page is given it in its address.
final class EditorServer {
    /// What the ready line says: where the server listens, and the token its page must send.
    struct Ready: Equatable {
        let port: Int
        let token: String
    }

    enum Failure: Error {
        case notStarted(String)
        case noAnswer
        case exited(Int32)
    }

    static let readyPrefix = "chalkmap-editor ready "           // editor/host.py READY
    private static let tokenCharacters = Set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")    // secrets.token_urlsafe
    static let startupSeconds = 30.0

    private let process = Process()
    private let toServer = Pipe()
    private let fromServer = Pipe()
    private var received = Data()
    private var answered = false
    private var stopping = false

    /// The port and token in a ready line, or nil for any other line.
    static func ready(inLine line: String) -> Ready? {
        let line = line.trimmingCharacters(in: .whitespacesAndNewlines)       // as the Python side strips it (host.heard)
        guard line.hasPrefix(readyPrefix) else { return nil }
        let words = line.dropFirst(readyPrefix.count).split(separator: " ", omittingEmptySubsequences: false)
        guard words.count == 2, let port = Int(words[0]), (1...65535).contains(port) else { return nil }
        let token = String(words[1])
        guard (32...128).contains(token.count), token.allSatisfy({ tokenCharacters.contains($0) }) else { return nil }
        return Ready(port: port, token: token)
    }

    /// The port and token announced in what the server has printed so far. A last line still being written is not read.
    static func ready(inOutput output: String) -> Ready? {
        guard let end = output.lastIndex(of: "\n") else { return nil }
        return output[..<end].split(separator: "\n").compactMap { ready(inLine: String($0)) }.first
    }

    /// Starts the server. `ready` is called once, on the main queue. `lost` is called on the main queue
    /// if the server ends by itself after it was ready.
    func start(_ launch: Launch, ready: @escaping (Result<Ready, Failure>) -> Void, lost: @escaping () -> Void) {
        process.executableURL = launch.python
        process.arguments = launch.pythonOptions + [launch.server.path, "--hosted"]
        process.environment = launch.environment
        process.standardInput = toServer
        process.standardOutput = fromServer
        let answer: (Result<Ready, Failure>) -> Void = { [weak self] result in
            guard let self, !self.answered else { return }
            self.answered = true
            ready(result)
        }
        fromServer.fileHandleForReading.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            // At the end of the stream this handler would be called again and again with nothing to read.
            if data.isEmpty { handle.readabilityHandler = nil; return }
            DispatchQueue.main.async {
                guard let self, !self.answered else { return }
                self.received.append(data)
                if let told = Self.ready(inOutput: String(decoding: self.received, as: UTF8.self)) { answer(.success(told)) }
            }
        }
        process.terminationHandler = { [weak self] ended in
            DispatchQueue.main.async {
                guard let self, !self.stopping else { return }
                if self.answered { lost() } else { answer(.failure(.exited(ended.terminationStatus))) }
            }
        }
        do {
            try process.run()
        } catch {
            return answer(.failure(.notStarted(error.localizedDescription)))
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.startupSeconds) { [weak self] in
            guard let self, !self.answered else { return }
            self.stop()                                         // a server that never answered must not linger, or report later
            answer(.failure(.noAnswer))
        }
    }

    /// The server's process, for a shell test that ends it as a crash would (ShellTest.swift).
    var processIdentifier: Int32 { process.processIdentifier }

    func stop() {
        stopping = true
        fromServer.fileHandleForReading.readabilityHandler = nil
        try? toServer.fileHandleForWriting.close()              // the server takes this as "the shell is gone"
        if process.isRunning { process.terminate() }
    }
}
