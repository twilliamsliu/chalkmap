import AppKit
import UniformTypeIdentifiers
import WebKit

/// The web view, with two of a browser's habits replaced: a trackpad pinch zooms the map (the engine
/// would magnify the whole page, or do nothing), and the right-click menu offers only what makes
/// sense in a program (no Reload, no Inspect, no Look Up).
final class EditorView: WKWebView {
    private static let keptMenuItems: Set<String> = ["WKMenuItemIdentifierCut", "WKMenuItemIdentifierCopy", "WKMenuItemIdentifierPaste"]
    var pinched: ((Double) -> Void)?

    override func magnify(with event: NSEvent) {
        pinched?(1 + Double(event.magnification))
    }

    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        for item in menu.items where !Self.keptMenuItems.contains(item.identifier?.rawValue ?? "") { menu.removeItem(item) }
    }
}

/// What the page last said about itself (`tellHost` in editor/static/app.js).
struct PageState {
    var can: [String: Bool] = [:]                               // what may be done now, by the page's own names
    var documentName: String?
    var edited = false
    var ready = false                                           // the page has spoken once: its commands exist
}

/// The one window: the editor page, and the native panels for what a browser would do with its own
/// (choosing a file to open, choosing where a download goes, asking before changes are thrown away).
final class EditorWindow: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, WKScriptMessageHandler, NSWindowDelegate {
    static let size = NSSize(width: 1360, height: 860)
    static let minimumSize = NSSize(width: 1100, height: 680)
    static let frameName = "editor"
    static let recipeExtension = "geomap"
    static let recipeExtensions = [recipeExtension, "json"]
    static let largestRecipeBytes = 200_000                     // the server takes a request of at most 256 KB
    static let leavingAnswerSeconds = 1.0                       // how long the page has to say whether it has changes
    static let saveStartSeconds = 3.0                           // how long a save asked for on closing has to reach its panel
    static let showAnywaySeconds = 3.0                          // show the window even if the page has not finished loading
    static let reloadsAllowed = 3                               // times the page is started again after its process died
    static let messageName = "geomaps"

    private struct Saving {
        let temporary: URL
        let destination: URL
        let isRecipe: Bool                                      // by what the page offered, not the name the user typed
        let then: Leaving?                                      // this save was chosen in the question about unsaved changes
    }

    /// What was about to happen when the question about unsaved changes came up.
    private enum Leaving {
        case close                                              // the window, and with it the program
        case replace                                            // the map: a new one, or another file (the page knows which)
    }

    let window: NSWindow
    private(set) var state = PageState()
    var heard: ((String) -> Void)?                              // development: every message from the page, as sent
    private let web: EditorView
    private let home: URL
    private var savings: [ObjectIdentifier: Saving] = [:]
    private var waitingToOpen: [URL] = []
    private var documentFile: URL?                              // where the recipe on screen was opened from or saved to
    private var afterSaving: Leaving?                           // the next recipe save is the one chosen in the question
    private var asking = false                                  // the closing question is on its way or on screen
    private(set) var mayClose = false                           // the user has settled what happens to unsaved changes
    private var shown = false
    private var reloads = 0

    init(port: Int, inspectable: Bool, fragment: String? = nil) {
        var address = URLComponents(string: "http://127.0.0.1:\(port)/")!
        address.fragment = fragment
        home = address.url!
        web = EditorView(frame: NSRect(origin: .zero, size: Self.size), configuration: WKWebViewConfiguration())
        window = NSWindow(contentRect: web.frame, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        super.init()
        web.configuration.userContentController.add(self, name: Self.messageName)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.pinched = { [weak self] factor in self?.ask("zoomBy", factor) }
        if #available(macOS 13.3, *) { web.isInspectable = inspectable }
        window.title = Text.appName
        window.contentView = web
        window.contentMinSize = Self.minimumSize
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.setFrameAutosaveName(Self.frameName)            // remembers size and place between launches
        web.load(URLRequest(url: home))
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.showAnywaySeconds) { [weak self] in self?.show() }
    }

    /// Shown once the page is drawn, so the window never appears as an empty white sheet.
    private func show() {
        guard !shown else { return }                           // once: a later reload must not pull a minimised window back up
        shown = true
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    // MARK: Talking with the page

    /// Calls one of the functions the page offers a shell (`window.geomapsEditor` in editor/static/app.js).
    private func ask(_ function: String, _ arguments: Any...) {
        web.callAsyncJavaScript("if (window.geomapsEditor) window.geomapsEditor[name](...values)", arguments: ["name": function, "values": arguments],
                                in: nil, in: .page, completionHandler: nil)
    }

    func run(_ command: EditorCommand) {
        ask("run", command.rawValue)
    }

    func allows(_ command: EditorCommand) -> Bool {
        state.can[command.needs] == true
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let text = message.body as? String, let data = text.data(using: .utf8),
              let news = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
        heard?(text)
        switch news["kind"] as? String {
        case "actions":
            state.can = news["can"] as? [String: Bool] ?? [:]
        case "document":
            state.documentName = news["name"] as? String
            state.edited = news["edited"] as? Bool ?? false
            showDocument()
        case "unsaved":                                         // a new map or another file was asked for over unsaved changes
            guard !asking, window.attachedSheet == nil else { return ask("stay") }
            asking = true
            askAboutChanges(before: .replace)
            return
        default:
            return
        }
        if !state.ready {
            state.ready = true
            waitingToOpen.forEach(open(file:))
            waitingToOpen = []
        }
    }

    /// The title bar says which file this is and, by the dot in the close button, whether it has changes.
    private func showDocument() {
        let named = documentFile.flatMap { $0.lastPathComponent == state.documentName ? $0 : nil }
        window.representedURL = named
        window.title = state.documentName ?? Text.appName
        window.isDocumentEdited = state.edited
    }

    func snapshot(to file: URL, then done: @escaping () -> Void) {
        web.takeSnapshot(with: nil) { image, _ in
            if let tiff = image?.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) {
                try? png.write(to: file)
            }
            done()
        }
    }

    // MARK: Navigation

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        show()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        show()
        warn(Text.cannotShow, error.localizedDescription)
    }

    /// The page's own process died: start it again, but not for ever if it keeps dying.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        reloads += 1
        state = PageState()
        if reloads > Self.reloadsAllowed { return warn(Text.cannotShow, Text.reopen) }
        webView.load(URLRequest(url: home))
    }

    /// The window shows the editor and nothing else: any other address goes to the user's browser.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        let ours = url.scheme == "blob" || (url.scheme == home.scheme && url.host == home.host && url.port == home.port)
        if ours { return decisionHandler(action.shouldPerformDownload ? .download : .allow) }
        if url.scheme == "http" || url.scheme == "https" { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    // MARK: Questions the page asks

    /// The page's only question is whether to throw unsaved changes away (`mayDiscard` in app.js).
    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = message
        alert.addButton(withTitle: Text.discard)
        alert.addButton(withTitle: Text.cancel)
        alert.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }

    // MARK: Opening a file

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = Self.recipeExtensions.compactMap { UTType(filenameExtension: $0) }
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.beginSheetModal(for: window) { [weak self] response in
            if response == .OK { self?.documentFile = panel.urls.first }
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    /// Opens a recipe handed over by the system: a file double-clicked in the Finder, or dropped on the icon.
    func open(file: URL) {
        guard state.ready else { return waitingToOpen.append(file) }
        window.makeKeyAndOrderFront(nil)
        do {
            let size = try file.resourceValues(forKeys: [.fileSizeKey]).fileSize ?? 0
            guard size <= Self.largestRecipeBytes else { return warn(Text.cannotOpen, Text.tooLarge) }
            guard let text = String(data: try Data(contentsOf: file), encoding: .utf8) else { return warn(Text.cannotOpen, Text.notText) }
            documentFile = file
            ask("openRecipe", file.lastPathComponent, text)
        } catch {
            warn(Text.cannotOpen, error.localizedDescription)
        }
    }

    // MARK: Saving what the page hands over (a recipe, a PNG, a PDF)

    /// The download is written to a temporary file and moved over the chosen one when complete, so a
    /// file the user chose to replace is never left half-written.
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.canCreateDirectories = true
        panel.nameFieldStringValue = suggestedFilename
        if let type = UTType(filenameExtension: (suggestedFilename as NSString).pathExtension) {
            panel.allowedContentTypes = [type]
            // A type the system has no declaration for (.geomap, until the packaged application declares it)
            // is not recognised in the name, and the panel would add the extension a second time.
            if type.isDynamic { panel.nameFieldStringValue = (suggestedFilename as NSString).deletingPathExtension }
        }
        let isRecipe = (suggestedFilename as NSString).pathExtension == Self.recipeExtension
        let then = isRecipe ? afterSaving : nil
        if isRecipe { afterSaving = nil }                       // it belongs to this one save from here on
        panel.beginSheetModal(for: window) { [weak self] answer in
            guard let self, answer == .OK, let destination = panel.url else {
                self?.ask("say", Text.notSaved)
                if then == .replace { self?.ask("stay") }
                return completionHandler(nil)
            }
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent("geomaps-\(UUID().uuidString)")
            do {
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            } catch {
                self.failed(error)
                if then == .replace { self.ask("stay") }
                return completionHandler(nil)
            }
            let temporary = folder.appendingPathComponent(destination.lastPathComponent)
            self.savings[ObjectIdentifier(download)] = Saving(temporary: temporary, destination: destination,
                                                              isRecipe: isRecipe, then: then)
            completionHandler(temporary)
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let saving = savings.removeValue(forKey: ObjectIdentifier(download)) else { return }
        let files = FileManager.default
        defer { try? files.removeItem(at: saving.temporary.deletingLastPathComponent()) }
        do {
            if files.fileExists(atPath: saving.destination.path) {
                _ = try files.replaceItemAt(saving.destination, withItemAt: saving.temporary)
            } else {
                try files.moveItem(at: saving.temporary, to: saving.destination)
            }
        } catch {
            if saving.then == .replace { ask("stay") }
            return failed(error)
        }
        let name = saving.destination.lastPathComponent
        guard saving.isRecipe else { return ask("say", Text.saved(name)) }
        documentFile = saving.destination
        ask("saved", name)                                      // the page now counts its changes as kept
        switch saving.then {
        case .close: close()
        case .replace: ask("proceed")
        case nil: break
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let saving = savings.removeValue(forKey: ObjectIdentifier(download)) {
            try? FileManager.default.removeItem(at: saving.temporary.deletingLastPathComponent())
            if saving.then == .replace { ask("stay") }
        } else if (error as NSError).code == NSURLErrorCancelled {
            return                                              // cancelled in the panel, and already said so
        }
        failed(error)
    }

    private func failed(_ error: Error) {
        ask("say", Text.cannotSave)
        warn(Text.cannotSave, error.localizedDescription)
    }

    private func warn(_ title: String, _ detail: String) {
        let alert = NSAlert()
        alert.alertStyle = .warning
        alert.messageText = title
        alert.informativeText = detail
        alert.addButton(withTitle: Text.ok)
        alert.beginSheetModal(for: window)
    }

    // MARK: Closing

    /// Closing the window ends the program, so it goes through `requestClose`, which asks first.
    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if !mayClose { requestClose() }
        return mayClose
    }

    /// Closes the window, after asking what to do with changes not yet saved. The page is asked afresh
    /// whether it has any, so that words still being typed in a box count; if it does not answer, what
    /// it last reported stands.
    func requestClose() {
        guard !asking else { return }
        if window.isMiniaturized { window.deminiaturize(nil) }
        guard window.attachedSheet == nil else { return window.makeKeyAndOrderFront(nil) }     // a panel is already asking something
        asking = true
        var answered = false
        let decide: (Bool) -> Void = { [weak self] edited in
            guard let self, !answered else { return }
            answered = true
            if edited { self.askAboutChanges(before: .close) } else { self.close() }
        }
        web.callAsyncJavaScript("return window.geomapsEditor ? window.geomapsEditor.leaving() : false", arguments: [:], in: nil, in: .page) { [weak self] result in
            decide((try? result.get()) as? Bool ?? self?.state.edited ?? false)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.leavingAnswerSeconds) { [weak self] in decide(self?.state.edited ?? false) }
    }

    /// Save, cancel, or go on without saving. Going on is `leaving`: closing the window, or letting the
    /// page replace its map. A save goes through the page and its panel, and `leaving` follows it.
    private func askAboutChanges(before leaving: Leaving) {
        let alert = NSAlert()
        alert.messageText = Text.unsaved(state.documentName)
        alert.informativeText = Text.unsavedDetail
        alert.addButton(withTitle: Text.save)
        alert.addButton(withTitle: Text.cancel)
        alert.addButton(withTitle: Text.dontSave)
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        alert.beginSheetModal(for: window) { [weak self] answer in
            guard let self else { return }
            self.asking = false
            switch answer {
            case .alertFirstButtonReturn:
                guard self.allows(.save) else {
                    if leaving == .replace { self.ask("stay") }
                    return self.ask("say", Text.busyNotSaved)
                }
                self.afterSaving = leaving
                self.run(.save)
                // If the save never reaches its panel, a later, ordinary save must not close the window or replace the map.
                DispatchQueue.main.asyncAfter(deadline: .now() + Self.saveStartSeconds) { [weak self] in
                    guard let self, self.afterSaving != nil else { return }
                    if self.afterSaving == .replace { self.ask("stay") }
                    self.afterSaving = nil
                }
            case .alertThirdButtonReturn:
                if leaving == .close { self.close() } else { self.ask("proceed") }
            default:
                if leaving == .replace { self.ask("stay") }
            }
        }
    }

    private func close() {
        asking = false
        mayClose = true
        window.close()
    }
}
