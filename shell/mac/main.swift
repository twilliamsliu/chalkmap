// 地理出圖 for the Mac: a window of its own around the editor page.
//
// It starts the editor's local server (editor/server.py --hosted) with Python, shows the page it
// serves in a web view, and supplies what a browser would: a menu bar, and panels for opening a
// file and for choosing where to save. Drawing the maps is all on the server's side.
//
//     swiftc -swift-version 5 -O -target arm64-apple-macos13.0 shell/mac/*.swift -o OUT/GeoMapsShell
//     OUT/GeoMapsShell --server editor/server.py
import AppKit

final class AppDelegate: NSObject, NSApplicationDelegate, NSMenuItemValidation {
    private let server = EditorServer()
    private var editor: EditorWindow?
    private var launch: Launch?
    private var filesToOpen: [URL] = []                         // handed over by the system before the window exists

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.mainMenu = AppMenu.build()
        let packaged = Bundle.main.bundleURL.pathExtension == "app"       // else a bare program, built for development
        switch Launch.resolve(arguments: CommandLine.arguments, resources: packaged ? Bundle.main.resourceURL : nil,
                              environment: ProcessInfo.processInfo.environment) {
        case .failure(let error):
            giveUp(Text.cannotStart, String(describing: error))
        case .success(let launch):
            self.launch = launch
            if launch.installed {
                if Launch.runsFromTemporaryCopy(Bundle.main.bundleURL) { return giveUp(Text.moveFirst, Text.moveFirstDetail) }
                Launch.trustOwnFiles(bundle: Bundle.main.bundleURL)
            }
            server.start(launch, ready: { [weak self] result in self?.serverAnswered(result) },
                         lost: { [weak self] in self?.giveUp(Text.stoppedUnexpectedly, Text.reopen) })
        }
    }

    private func serverAnswered(_ result: Result<Int, EditorServer.Failure>) {
        guard let launch else { return }
        switch result {
        case .failure(let failure):
            giveUp(Text.cannotStart, reason(failure))
        case .success(let port):
            let checking = launch.snapshot != nil
            let editor = EditorWindow(port: port, inspectable: !launch.installed, fragment: checking && launch.recipe == nil ? "taiwan" : nil)
            self.editor = editor
            (filesToOpen + [launch.recipe].compactMap { $0 }).forEach(editor.open(file:))
            filesToOpen = []
            if let file = launch.snapshot { check(editor, into: file) }
        }
    }

    // MARK: Files from the system (a recipe double-clicked in the Finder, or dropped on the icon)

    func application(_ application: NSApplication, open urls: [URL]) {
        if let editor { urls.forEach(editor.open(file:)) } else { filesToOpen += urls }
    }

    // MARK: Menu commands for the page

    @objc func runEditorCommand(_ sender: NSMenuItem) {
        if let command = AppMenu.command(of: sender) { editor?.run(command) }
    }

    /// A menu item is available exactly when the page's own button for it is.
    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        guard let command = AppMenu.command(of: item) else { return true }
        guard let editor, editor.window.attachedSheet == nil else { return false }      // a panel is up: answer it first
        return editor.allows(command)
    }

    // MARK: Ending

    /// Quitting goes through the window's close, which asks about unsaved changes.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let editor, !editor.mayClose else { return .terminateNow }
        editor.requestClose()                                   // closing the window then ends the program
        return .terminateCancel
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationWillTerminate(_ notification: Notification) { server.stop() }

    private func reason(_ failure: EditorServer.Failure) -> String {
        let log = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first?
            .appendingPathComponent("GeoTeacherMaps/editor.log").path ?? ""
        let hint = launch?.installed == true ? "\n\n" + Text.logHint(log) : ""
        switch failure {
        case .notStarted(let why): return "出圖程式無法執行：\(why)" + hint
        case .noAnswer: return "出圖程式啟動後沒有回應。" + hint
        case .exited(let status): return "出圖程式一啟動就結束了（代碼 \(status)）。" + hint
        }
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

    // MARK: Checking a build (`--check FILE [--recipe FILE]`)

    /// Lets the page draw, presses View > Zoom Out through the menu as a user would, then asks for a new
    /// map over that change. Prints what the page reported, which menu items are available and whether
    /// the question about unsaved changes came up, saves a picture, and quits without asking.
    private func check(_ editor: EditorWindow, into file: URL) {
        let say: (String) -> Void = { FileHandle.standardOutput.write(($0 + "\n").data(using: .utf8)!) }
        editor.heard = { say("page: \($0)") }
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) {
            say("menus before: \(self.menuStates())")
            if let view = NSApp.mainMenu?.item(withTitle: "顯示方式")?.submenu, let zoomOut = view.item(withTitle: "縮小") {
                view.performActionForItem(at: view.index(of: zoomOut))
            }
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
                say("menus after: \(self.menuStates())")
                say("title: \(editor.window.title) edited: \(editor.window.isDocumentEdited)")
                editor.run(.new)                                // over the change just made: must ask, not start over
                DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
                    say("asked about unsaved changes: \(editor.window.attachedSheet != nil)")
                    editor.snapshot(to: file) { exit(0) }
                }
            }
        }
    }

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
