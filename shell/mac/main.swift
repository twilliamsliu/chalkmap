// Chalkmap 地理出圖 for the Mac: a window of its own around the editor page.
//
// It starts the editor's local server (editor/server.py --hosted) with Python, shows the page it
// serves in a web view, and supplies what a browser would: a menu bar, and panels for opening a
// file and for choosing where to save. Drawing the maps is all on the server's side.
//
//     swiftc -swift-version 5 -O -target arm64-apple-macos13.0 shell/mac/*.swift -o OUT/Chalkmap
//     OUT/Chalkmap --server editor/server.py
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    private let server = EditorServer()
    private let recent = RecentFiles()
    private lazy var recentMenu = RecentMenu(recent)
    private let texts = TextWindows()
    private var editor: EditorWindow?
    private var launch: Launch?
    private var filesToOpen: [URL] = []                         // handed over by the system before the window exists
    private(set) var lossAlert: NSAlert?                        // what is said when the server ends unexpectedly, while it is on screen (ShellTest.swift)
    private var shellTest: ShellTest?

    /// The window comes up at once with the splash in it. Starting has three steps, each named there while it runs: clearing the "downloaded" mark
    /// from the application's own files (installed copies only), starting the server, loading the page.
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSWindow.allowsAutomaticWindowTabbing = false           // one window: no "Show Tab Bar" in the menus
        NSApp.mainMenu = AppMenu.build(recent: recentMenu)
        let packaged = Bundle.main.bundleURL.pathExtension == "app"       // else a bare program, built for development
        switch Launch.resolve(arguments: CommandLine.arguments, resources: packaged ? Bundle.main.resourceURL : nil,
                              environment: ProcessInfo.processInfo.environment) {
        case .failure(let error):
            giveUp(Text.cannotStart, String(describing: error))
        case .success(let launch):
            self.launch = launch
            if launch.installed && Launch.runsFromTemporaryCopy(Bundle.main.bundleURL) { return giveUp(Text.moveFirst, Text.moveFirstDetail) }
            if launch.installed && ProcessInfo.processInfo.environment[Launch.stateVariable] == nil { Launch.moveOldSupportFolder() }
            if launch.shellTest == "list" { print(ShellTest.names.joined(separator: "\n")); exit(0) }
            let editor = EditorWindow(inspectable: !launch.installed, recent: recent,
                                      testing: launch.pageTest != nil || launch.shellTest != nil, muted: launch.pageTest != nil)
            self.editor = editor
            // The "downloaded" mark is cleared from the application's own files first, when it has one.
            let bundle = Bundle.main.bundleURL
            guard launch.installed, Launch.isMarkedDownloaded(bundle) else {
                editor.say(Text.startingEngine)
                return startServer(launch)
            }
            editor.say(Text.checkingFiles)
            var begun = false                                   // touched on the main thread only
            let begin = { [weak self] in
                guard !begun else { return }
                begun = true
                self?.editor?.say(Text.startingEngine)
                self?.startServer(launch)
            }
            // Off the main thread: it touches every file in the application, and the splash must keep moving meanwhile.
            DispatchQueue.global(qos: .userInitiated).async {
                Launch.trustOwnFiles(bundle: bundle)
                DispatchQueue.main.async(execute: begin)
            }
            // Not waited for without end: the worst of starting unfinished is the system asking once more about a file.
            DispatchQueue.main.asyncAfter(deadline: .now() + Launch.trustPatience, execute: begin)
        }
    }

    private func startServer(_ launch: Launch) {
        server.start(launch, ready: { [weak self] result in self?.serverAnswered(result) },
                     lost: { [weak self] in self?.serverLost() })
    }

    private func serverAnswered(_ result: Result<EditorServer.Ready, EditorServer.Failure>) {
        guard let launch else { return }
        switch result {
        case .failure(let failure):
            giveUp(Text.cannotStart, reason(failure))
        case .success(let told):
            guard let editor else { return }
            editor.say(Text.preparingWindow)
            let checking = launch.snapshot != nil && launch.pageTest == nil
            editor.load(port: told.port, token: told.token, fragment: checking && launch.recipe == nil && !launch.startCard ? "taiwan" : nil)
            editor.handOver(filesToOpen + [launch.recipe].compactMap { $0 })
            filesToOpen = []
            if let script = launch.pageTest { pageTest(editor, script, picture: launch.snapshot) }
            else if let name = launch.shellTest {
                let server = self.server
                Task { @MainActor [weak self] in
                    let test = ShellTest(name, editor: editor, loseServer: { kill(server.processIdentifier, SIGKILL) },
                                         lossAlert: { self?.lossAlert })
                    self?.shellTest = test
                    test.run()
                }
            }
            else if let file = launch.snapshot { check(editor, into: file, startCard: launch.startCard) }
        }
    }

    // MARK: Files from the system (a recipe double-clicked in the Finder, or a recipe or data dropped on the icon)

    func application(_ application: NSApplication, open urls: [URL]) {
        if let editor, editor.loading { editor.handOver(urls) } else { filesToOpen += urls }
    }

    @objc func addData(_ sender: Any?) {
        editor?.chooseData()
    }

    // MARK: Menu commands for the page

    @objc func runEditorCommand(_ sender: NSMenuItem) {
        if let command = AppMenu.command(of: sender) { editor?.run(command) }
    }

    /// A menu item is available exactly when the page's own button for it is.
    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        switch item.action {
        case RecentMenu.clear: return !recent.files.isEmpty
        case #selector(showHelp(_:)): return launch.map { FileManager.default.fileExists(atPath: $0.help.path) } ?? false
        case #selector(showTerms(_:)): return launch.map { FileManager.default.fileExists(atPath: $0.terms.path) } ?? false
        case #selector(showNotices(_:)), #selector(revealLicences(_:)): return notices != nil
        case #selector(addData(_:)):
            guard let editor, editor.window.attachedSheet == nil else { return false }
            return editor.allows(.packs)
        default: break
        }
        let command = item.action == RecentMenu.open ? EditorCommand.open : AppMenu.command(of: item)
        guard let command else { return true }
        guard let editor, editor.window.attachedSheet == nil else { return false }      // a panel is up: answer it first
        return editor.allows(command)
    }

    // MARK: Recent files

    @objc func openRecent(_ sender: NSMenuItem) {
        if let file = sender.representedObject as? URL { editor?.open(file: file) }
    }

    @objc func clearRecent(_ sender: NSMenuItem) {
        recent.clear()
    }

    // MARK: Help

    /// The notices that go with an installed copy (packaging/build_mac.py writes them); a development run has none.
    private var notices: URL? {
        guard launch?.installed == true, let file = Bundle.main.resourceURL?.appendingPathComponent("licenses/NOTICE.md"),
              FileManager.default.fileExists(atPath: file.path) else { return nil }
        return file
    }

    /// The system's About panel, with the project's name beside the program's.
    @objc func showAbout(_ sender: Any?) {
        NSApp.orderFrontStandardAboutPanel(options: [.applicationName: Text.productName])
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func showHelp(_ sender: Any?) {
        if let file = launch?.help { showText(file, Text.help) }
    }

    @objc func showTerms(_ sender: Any?) {
        if let file = launch?.terms { showText(file, Text.terms) }
    }

    @objc func showNotices(_ sender: Any?) {
        if let file = notices { showText(file, Text.notices) }
    }

    @objc func revealLicences(_ sender: Any?) {
        if let file = notices { NSWorkspace.shared.activateFileViewerSelecting([file]) }
    }

    private func showText(_ file: URL, _ title: String) {
        if texts.show(file, title: title) { return }
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = Text.cannotShowText
        alert.informativeText = file.path
        alert.addButton(withTitle: Text.ok)
        alert.runModal()
    }

    // MARK: Ending

    /// Quitting goes through the window's close, which asks about unsaved changes.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let editor, !editor.mayClose else { return .terminateNow }
        editor.requestClose()                                   // closing the window then ends the program
        return .terminateCancel
    }

    /// A shell test watches the window close, and ends the program itself once it has seen what it waits for.
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { launch?.shellTest == nil }

    func applicationWillTerminate(_ notification: Notification) { server.stop() }

    private func reason(_ failure: EditorServer.Failure) -> String {
        let log = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent(Launch.supportFolder).appendingPathComponent("editor.log").path ?? ""
        let hint = launch?.installed == true ? "\n\n" + Text.logHint(log) : ""
        switch failure {
        case .notStarted(let why): return "出圖程式無法執行：\(why)" + hint
        case .noAnswer: return "出圖程式啟動後沒有回應。" + hint
        case .exited(let status): return "出圖程式一啟動就結束了（代碼 \(status)）。" + hint
        }
    }

    /// The server ended after the editor was up. The window closes after this is said, through the editor,
    /// which still lets unsaved changes be saved: closing is never left to a question that can be put off.
    private func serverLost() {
        guard let editor, !editor.mayClose else { return giveUp(Text.stoppedUnexpectedly, Text.reopen) }
        let alert = NSAlert()
        alert.alertStyle = .critical
        alert.messageText = Text.stoppedUnexpectedly
        alert.informativeText = Text.reopenAfterSaving
        alert.addButton(withTitle: Text.ok)
        NSApp.activate(ignoringOtherApps: true)
        lossAlert = alert
        alert.runModal()
        lossAlert = nil
        editor.closeAfterLoss()
    }

    private func giveUp(_ title: String, _ detail: String) {
        let alert = NSAlert()
        alert.alertStyle = .critical
        alert.messageText = title
        alert.informativeText = detail
        alert.addButton(withTitle: Text.ok)
        NSApp.activate(ignoringOtherApps: true)
        alert.runModal()
        NSApp.terminate(nil)
    }

    // MARK: Checking a build (`--check FILE [--recipe FILE | --stage start]`)

    /// Lets the page draw, presses View > Zoom Out through the menu as a user would, undoes and redoes
    /// that, then shows the templates and starts one over the change. Prints what the page reported, which menu items
    /// are available, whether Undo took the change back and whether the question about unsaved changes
    /// came up; saves a picture of the page (and one of the splash, beside it), and quits without asking.
    /// With `--stage start` it only pictures the start card. With `--recipe FILE` it also presses File >
    /// Save after the change, which must write over FILE without a panel: give it a copy.
    private func check(_ editor: EditorWindow, into file: URL, startCard: Bool) {
        editor.heard = { Self.say("page: \($0.prefix(400))") }
        let beside = file.deletingPathExtension().appendingPathExtension("splash.png")
        if let picture = editor.splashPicture() { try? picture.write(to: beside) }
        // The terms come up first, as on any first launch; the check answers them in its own folder (Launch.checking).
        Self.after(2) { editor.press("terms-accept") }
        Self.after(3) { editor.press("tour-later") }
        if startCard {
            return Self.after(4) {
                Self.say(Self.document(editor))
                editor.snapshot(to: file) { exit(0) }
            }
        }
        Self.after(5) { self.checkChanging(editor, into: file) }
    }

    /// Zooms out from the menu, saves over the recipe given if there is one, then undoes and redoes the change.
    private func checkChanging(_ editor: EditorWindow, into file: URL) {
        Self.say("menus before: \(menuStates())")
        Self.press("顯示方式", "縮小")
        Self.after(4) {
            Self.say("menus after: \(self.menuStates())")
            Self.say(Self.document(editor))
            let opened = self.launch?.recipe != nil
            if opened { Self.press("檔案", "儲存") }
            Self.after(opened ? 2 : 0) {
                if opened { Self.say("after save: \(Self.document(editor)) panel: \(editor.window.attachedSheet != nil)") }
                Self.press("編輯", "還原")
                Self.after(3) {
                    Self.say("after undo: \(Self.document(editor))")
                    Self.press("編輯", "重做")
                    Self.after(3) {
                        Self.say("after redo: \(Self.document(editor))")
                        self.checkLeaving(editor, into: file)
                    }
                }
            }
        }
    }

    /// Shows the templates over the changed map (nothing asked), then starts one in its place (asked first).
    private func checkLeaving(_ editor: EditorWindow, into file: URL) {
        editor.run(.new)
        Self.after(1) {
            Self.say("asked on showing the templates: \(editor.window.attachedSheet != nil)")
            editor.press("start-template")
            Self.after(1.5) {
                Self.say("asked about unsaved changes: \(editor.window.attachedSheet != nil)")
                editor.snapshot(to: file) { exit(0) }
            }
        }
    }

    private static func say(_ line: String) {
        FileHandle.standardOutput.write((line + "\n").data(using: .utf8)!)
    }

    private static func after(_ seconds: Double, _ then: @escaping () -> Void) {
        DispatchQueue.main.asyncAfter(deadline: .now() + seconds, execute: then)
    }

    /// Chooses a menu item as a user would, by the titles of its menu and of itself.
    private static func press(_ menu: String, _ title: String) {
        if let items = NSApp.mainMenu?.item(withTitle: menu)?.submenu, let item = items.item(withTitle: title) {
            items.performActionForItem(at: items.index(of: item))
        }
    }

    private static func document(_ editor: EditorWindow) -> String {
        "title: \(editor.window.title) edited: \(editor.window.isDocumentEdited)"
    }

    /// Runs a test script in the page once the page has started, prints what the script returns after
    /// "page-test: ", and quits: with 0 when the script ran to its end, whatever it found. The script waits
    /// for what it needs itself; one that never ends is stopped. With `--check FILE` beside it, a picture of the
    /// page as the script left it is saved to FILE: a way to look at a state of the page that takes steps to reach.
    private func pageTest(_ editor: EditorWindow, _ file: URL, picture: URL?) {
        let say: (String) -> Void = { FileHandle.standardOutput.write(($0 + "\n").data(using: .utf8)!) }
        guard let script = try? String(contentsOf: file, encoding: .utf8) else { say("page-test: cannot read \(file.path)"); exit(2) }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.pageTestPatience) { say("page-test: timed out"); exit(3) }
        editor.whenPageIsUp {
            editor.runTest(script) { result in
                switch result {
                case .success(let text):
                    say("page-test: \(text)")
                    if let picture { editor.snapshot(to: picture) { exit(0) } } else { exit(0) }
                case .failure(let error): say("page-test: script failed: \(error.localizedDescription) \((error as NSError).userInfo["WKJavaScriptExceptionMessage"] ?? "")"); exit(2)
                }
            }
        }
    }

    private static let pageTestPatience = 420.0

    private func menuStates() -> String {
        (NSApp.mainMenu?.items ?? []).flatMap { $0.submenu?.items ?? [] }.filter { AppMenu.command(of: $0) != nil }
            .map { "\($0.title)=\(validateMenuItem($0) ? "on" : "off")" }.joined(separator: " ")
    }
}

let delegate = AppDelegate()
let application = NSApplication.shared
application.setActivationPolicy(.regular)
application.delegate = delegate
application.run()
