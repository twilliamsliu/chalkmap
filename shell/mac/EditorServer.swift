import Foundation

/// The editor's local server as a child of this application: started with it, stopped with it.
///
/// The server prints one line, "geomaps-editor ready PORT", when it listens, and stops when its standard
/// input closes. So it also stops if this application crashes, with nothing left running behind.
final class EditorServer {
    enum Failure: Error {
        case notStarted(String)
        case noAnswer
        case exited(Int32)
    }

    static let readyPrefix = "geomaps-editor ready "           // editor/host.py READY
    static let startupSeconds = 30.0

    private let process = Process()
    private let toServer = Pipe()
    private let fromServer = Pipe()
    private var received = Data()
    private var answered = false
    private var stopping = false

    /// The port in a ready line, or nil for any other line.
    static func port(inLine line: String) -> Int? {
        guard line.hasPrefix(readyPrefix), let port = Int(line.dropFirst(readyPrefix.count)), (1...65535).contains(port) else { return nil }
        return port
    }

    /// The port announced in what the server has printed so far. A last line still being written is not read.
    static func port(inOutput output: String) -> Int? {
        guard let end = output.lastIndex(of: "\n") else { return nil }
        return output[..<end].split(separator: "\n").compactMap { port(inLine: String($0)) }.first
    }

    /// Starts the server. `ready` is called once, on the main queue. `lost` is called on the main queue
    /// if the server ends by itself after it was ready.
    func start(_ launch: Launch, ready: @escaping (Result<Int, Failure>) -> Void, lost: @escaping () -> Void) {
        process.executableURL = launch.python
        process.arguments = launch.pythonOptions + [launch.server.path, "--hosted"]
        process.environment = launch.environment
        process.standardInput = toServer
        process.standardOutput = fromServer
        let answer: (Result<Int, Failure>) -> Void = { [weak self] result in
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
                if let port = Self.port(inOutput: String(decoding: self.received, as: UTF8.self)) { answer(.success(port)) }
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
