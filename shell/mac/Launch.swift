import Foundation

/// The words the shell itself shows. The editor page has its own.
enum Text {
    static let appName = "地理出圖"                               // what the menus call it, as the Finder and the Dock do (build_mac.py)
    static let productName = "Chalkmap 地理出圖"                  // the project's name and the program's, where both are shown
    static let tagline = "簡易乾淨的出圖工具"
    static let cannotStart = "地理出圖沒有辦法啟動"
    static let stoppedUnexpectedly = "出圖程式意外結束了"
    static let reopen = "請重新打開「地理出圖」。還沒儲存的設定不會保留。"
    static let reopenAfterSaving = "請重新打開「地理出圖」。有還沒儲存的更動的話，按「好」之後可以先存起來。"
    static let cannotSave = "檔案沒有存成功"
    static let cannotShow = "編輯畫面沒有辦法顯示"
    static let notSaved = "沒有儲存"
    static let ok = "好"
    static let cancel = "取消"
    static let discard = "放棄更動"
    static let save = "儲存"
    static let dontSave = "不儲存"
    static let busyNotSaved = "正在出圖，還不能儲存。等這一步完成後再試一次。"
    static let unsavedDetail = "不儲存的話，這些更動就沒有了。"
    static let moveFirst = "請先把「地理出圖」移到「應用程式」資料夾"
    static let moveFirstDetail = "現在是從下載後解開的位置直接打開的，這樣程式沒有辦法正常運作。\n\n請結束後，把「地理出圖」拖到「應用程式」資料夾，再從那裡打開。"
    static let cannotOpen = "這個檔案打不開"
    static let tooLarge = "檔案太大，不像是「地理出圖」的地圖檔。"
    static let fileGone = "這個檔案已經不在原來的位置了。"
    static let untitled = "未命名"
    static let checkingFiles = "正在檢查檔案⋯"
    static let startingEngine = "正在啟動出圖程式⋯"
    static let preparingWindow = "正在準備畫面⋯"
    static let cannotPrint = "沒有辦法列印"
    static let printUnreadable = "要列印的檔案讀不出來。"
    static let sentToPrinter = "已送到印表機"
    static let notPrinted = "沒有列印"
    static let copied = "已複製圖片，可以直接貼進簡報或講義"
    static let notCopied = "沒有複製：圖片讀不出來"
    static let help = "「地理出圖」使用說明"
    static let notices = "資料來源與授權"
    static let terms = "使用條款"
    static let cannotShowText = "這份說明打不開"
    static let notText = "檔案的內容不是文字。"
    static let chooseData = "選擇要安裝的圖資：圖資包，或從機關網站下載的 zip、.tif，或解壓縮後的資料夾。可以一次選好幾個。"
    static let addDataButton = "安裝"
    static func unsaved(_ name: String?) -> String { name.map { "要儲存對「\($0)」所做的更動嗎？" } ?? "要儲存這張還沒命名的圖嗎？" }
    static func logHint(_ path: String) -> String { "詳細的紀錄在：\n\(path)" }
}

enum LaunchError: Error, CustomStringConvertible {
    case usage
    case missing(String)

    var description: String {
        switch self {
        case .usage: return "usage: Chalkmap --server PATH/TO/editor/server.py [--python PATH] [--check SNAPSHOT.png [--recipe FILE | --stage start]] [--page-test SCRIPT.js [--check SNAPSHOT.png]] [--shell-test NAME|list]"
        case .missing(let path): return "找不到必要的檔案：\(path)"
        }
    }
}

/// What to run to get the editor's server, and how this copy was started.
struct Launch {
    static let developmentPython = "/usr/bin/python3"
    static let resourcesVariable = "CHALKMAP_RESOURCES"          // read by geomaps/paths.py
    static let stateVariable = "CHALKMAP_STATE"                  // likewise: where what the user has said once and for all is kept

    let python: URL
    let server: URL
    let pythonOptions: [String]                                 // before the server's path on the command line
    let environment: [String: String]
    let installed: Bool
    let snapshot: URL?                                          // for checking a build: save a picture of the page and quit
    let recipe: URL?                                            // with `snapshot`: a recipe to open first
    let startCard: Bool                                         // with `snapshot`: picture the start card, and draw nothing
    var pageTest: URL? = nil                                    // development: run this script in the page, print what it returns, quit
    var shellTest: String? = nil                                // development: act out this scenario of the shell's own (ShellTest.swift), quit

    /// The help text, which lies beside the server so that every shell shows the same one.
    var help: URL { server.deletingLastPathComponent().appendingPathComponent("help.md") }
    /// The terms of use, beside the help; the page asks for them to be agreed to, and this shows them again.
    var terms: URL { server.deletingLastPathComponent().appendingPathComponent("terms.md") }

    /// A check of a build (`--check`) agrees to the terms itself, so it keeps what the user has said in a folder of its own:
    /// it never answers for the user, and a machine where they have not yet agreed checks the same as any other.
    static func checking(_ environment: [String: String], _ snapshot: URL?) -> [String: String] {
        guard snapshot != nil else { return environment }
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("chalkmap-check-\(UUID().uuidString)")
        return environment.merging([stateVariable: folder.path]) { _, ours in ours }
    }

    /// Installed (`resources` is the application's resources folder): everything is inside the application.
    /// Development (`resources` is nil, the program is a bare file): the caller says where the server is.
    static func resolve(arguments: [String], resources: URL?, environment: [String: String],
                        exists: (String) -> Bool = FileManager.default.fileExists) -> Result<Launch, LaunchError> {
        let snapshot = value(after: "--check", in: arguments).map { URL(fileURLWithPath: $0) }
        let recipe = value(after: "--recipe", in: arguments).map { URL(fileURLWithPath: $0) }
        let startCard = value(after: "--stage", in: arguments) == "start"
        // Inside an application everything is in its resources; a copy with a part missing is damaged,
        // and must say so and not ask for a developer's arguments.
        if let resources {
            let python = resources.appendingPathComponent("python/bin/python3")
            let server = resources.appendingPathComponent("app/editor/server.py")
            for needed in [server, python] where !exists(needed.path) { return .failure(.missing(needed.path)) }
            let settings = checking(environment.merging([resourcesVariable: resources.path]) { _, ours in ours }, snapshot)
            return .success(Launch(python: python, server: server, pythonOptions: isolated + compiledElsewhere(),
                                   environment: settings, installed: true, snapshot: snapshot, recipe: recipe, startCard: startCard))
        }
        guard let server = value(after: "--server", in: arguments) else { return .failure(.usage) }
        let python = value(after: "--python", in: arguments) ?? developmentPython
        for path in [server, python] where !exists(path) { return .failure(.missing(path)) }
        let pageTest = value(after: "--page-test", in: arguments).map { URL(fileURLWithPath: $0) }
        var launch = Launch(python: URL(fileURLWithPath: python), server: URL(fileURLWithPath: server), pythonOptions: isolated,
                            environment: pageTest == nil ? checking(environment, snapshot) : environment,
                            installed: false, snapshot: snapshot, recipe: recipe, startCard: startCard)
        launch.pageTest = pageTest
        launch.shellTest = value(after: "--shell-test", in: arguments)
        return .success(launch)
    }

    /// macOS runs a downloaded application that was opened where it was unpacked from a read-only copy at
    /// a path that changes every time. There the "downloaded" mark on the helper programs cannot be
    /// cleared, and Python's compiled files would pile up under a new path each launch.
    static func runsFromTemporaryCopy(_ bundle: URL) -> Bool { bundle.path.contains("/AppTranslocation/") }

    private static let isolated = ["-I"]                        // no user site-packages, no PYTHON* variables

    /// The user's own folder under Application Support (geomaps/paths.py APP_FOLDER), and its name until 0.18.0.
    static let supportFolder = "Chalkmap"
    static let oldSupportFolder = "GeoTeacherMaps"

    /// Moves the folder of an earlier version to the new name, once, before anything is written there: the data
    /// added, the terms agreed to and the log stay the user's. Left alone when the new one is there already.
    static func moveOldSupportFolder(_ files: FileManager = .default, support: URL? = nil) {
        guard let support = support ?? files.urls(for: .applicationSupportDirectory, in: .userDomainMask).first else { return }
        let old = support.appendingPathComponent(oldSupportFolder), new = support.appendingPathComponent(supportFolder)
        guard files.fileExists(atPath: old.path), !files.fileExists(atPath: new.path) else { return }
        try? files.moveItem(at: old, to: new)
    }

    /// Python keeps compiled copies of the modules it loads beside them, which here would be inside the
    /// application: it may be read-only there, and a file added breaks the application's seal. Keeps
    /// them with the user's other throwaway files instead (geomaps/paths.py: the cache folder).
    private static func compiledElsewhere() -> [String] {
        guard let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first else { return ["-B"] }
        return ["-X", "pycache_prefix=" + support.appendingPathComponent(supportFolder).appendingPathComponent("cache/pycache").path]
    }

    /// The application's helper programs (Python, the engine) arrived in the same download and carry the
    /// same "downloaded" mark, which would stop each of them separately although the user has just chosen
    /// to open the application. Clears it for the application's own files. Fails harmlessly when the
    /// application sits in a read-only place.
    ///
    /// Done here and not by running `xattr`: started from an application opened in the Finder, that
    /// program was seen to stall for minutes, with the window waiting behind it.
    private static let mark = "com.apple.quarantine"
    /// How long starting waits for `trustOwnFiles`. The system has been seen to hold one of these calls for
    /// minutes (an application just moved into place, still being scanned): the program starts without it then.
    static let trustPatience = 6.0

    /// Whether the application carries the "downloaded" mark: only then is there anything for `trustOwnFiles` to do.
    static func isMarkedDownloaded(_ bundle: URL) -> Bool {
        getxattr(bundle.path, mark, nil, 0, 0, XATTR_NOFOLLOW) >= 0
    }

    static func trustOwnFiles(bundle: URL) {
        removexattr(bundle.path, mark, XATTR_NOFOLLOW)
        guard let inside = FileManager.default.enumerator(at: bundle, includingPropertiesForKeys: nil) else { return }
        for case let file as URL in inside { removexattr(file.path, mark, XATTR_NOFOLLOW) }
    }

    private static func value(after flag: String, in arguments: [String]) -> String? {
        guard let index = arguments.firstIndex(of: flag), index + 1 < arguments.count else { return nil }
        return arguments[index + 1]
    }
}
