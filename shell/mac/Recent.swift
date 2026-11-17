import Foundation

/// The recipe files opened or saved lately, newest first, kept between launches.
final class RecentFiles {
    static let key = "recentFiles"
    static let limit = 8

    var changed: (() -> Void)?
    private let store: UserDefaults

    init(store: UserDefaults = .standard) {
        self.store = store
    }

    var files: [URL] { paths.map { URL(fileURLWithPath: $0) } }

    /// A short name for where each file is, the same from one launch to the next. The page keeps a small
    /// picture of each map under it, without being told the path.
    var keys: [String] { paths.map(Self.key(of:)) }

    /// FNV-1a over the path's bytes, in hexadecimal. `hashValue` will not do: it differs from launch to launch.
    static func key(of path: String) -> String {
        let hash = path.utf8.reduce(UInt64(0xcbf29ce484222325)) { ($0 ^ UInt64($1)) &* 0x100000001b3 }
        return String(hash, radix: 16)
    }

    private var paths: [String] { store.stringArray(forKey: Self.key) ?? [] }

    /// `list` with `path` moved or added to the front, and no longer than `limit`.
    static func adding(_ path: String, to list: [String], limit: Int) -> [String] {
        Array(([path] + list.filter { $0 != path }).prefix(limit))
    }

    func note(_ file: URL) {
        keep(Self.adding(file.standardizedFileURL.path, to: paths, limit: Self.limit))
    }

    func forget(_ file: URL) {
        keep(paths.filter { $0 != file.standardizedFileURL.path })
    }

    func clear() {
        keep([])
    }

    private func keep(_ next: [String]) {
        guard next != paths else { return }
        store.set(next, forKey: Self.key)
        changed?()
    }
}
