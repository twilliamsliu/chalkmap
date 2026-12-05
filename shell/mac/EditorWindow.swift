import AppKit
import PDFKit
import UniformTypeIdentifiers
import WebKit

/// The web view, with three of a browser's habits replaced: a trackpad pinch zooms the map (the engine
/// would magnify the whole page, or do nothing), the right-click menu offers only what makes sense in
/// a program (no Reload, no Inspect, no Look Up), and a file dropped on it is opened as a recipe, or
/// added as data when it is a zip, a .tif or a folder (a browser would leave the page to show the file).
final class EditorView: WKWebView {
    private static let keptMenuItems: Set<String> = ["WKMenuItemIdentifierCut", "WKMenuItemIdentifierCopy", "WKMenuItemIdentifierPaste"]
    var pinched: ((Double) -> Void)?
    var dropped: (([URL]) -> Void)?
    var recipeExtensions: [String] = []
    var isData: ((URL) -> Bool)?

    /// The files in a drag, or nil when it carries none (text dragged into a box is the page's own business).
    private func files(in drag: NSDraggingInfo) -> [URL]? {
        let found = drag.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL] ?? []
        return found.isEmpty ? nil : found
    }

    /// The files of a drag the window takes: recipes, and what data can come in.
    private func taken(_ files: [URL]) -> [URL] {
        files.filter { recipeExtensions.contains($0.pathExtension.lowercased()) || isData?($0) == true }
    }

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        guard let files = files(in: sender) else { return super.draggingEntered(sender) }
        return taken(files).isEmpty ? [] : .copy
    }

    override func draggingUpdated(_ sender: NSDraggingInfo) -> NSDragOperation {
        guard let files = files(in: sender) else { return super.draggingUpdated(sender) }
        return taken(files).isEmpty ? [] : .copy
    }

    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        guard let files = files(in: sender) else { return super.performDragOperation(sender) }
        let wanted = taken(files)
        if !wanted.isEmpty { dropped?(wanted) }
        return !wanted.isEmpty
    }

    override func magnify(with event: NSEvent) {
        pinched?(1 + Double(event.magnification))
    }

    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        for item in menu.items where !Self.keptMenuItems.contains(item.identifier?.rawValue ?? "") { menu.removeItem(item) }
    }
}

/// What the page last said about itself (`tellHost` in editor/static/shell.js).
struct PageState {
    var can: [String: Bool] = [:]                               // what may be done now, by the page's own names
    var documentName: String?
    var edited = false
    var started = false                                         // a map is on screen, not the start card
    var ready = false                                           // the page has spoken once: its commands exist
}

/// The one window: the editor page, and the native panels for what a browser would do with its own
/// (choosing a file to open, choosing where a download goes, asking before changes are thrown away).
final class EditorWindow: NSObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, WKScriptMessageHandler, NSWindowDelegate {
    static let size = NSSize(width: 1360, height: 860)
    static let minimumSize = NSSize(width: 1100, height: 680)
    static let frameName = "editor"
    static let recipeExtension = "chalkmap"
    static let recipeExtensions = [recipeExtension, "geomap", "json"]       // .geomap: recipe files saved until 0.18.0
    static let layerExtensions = ["kml", "kmz", "gpx", "geojson", "json", "csv", "txt", "tsv", "zip"]   // a layer of the user's own (geomaps/userdata.py)
    // And folders: what the agencies' downloads come as (geomaps/intake.py). A .csv is the list of addresses some data
    // sets' pages offer instead: added, it is told for what it is.
    static let dataExtensions = ["zip", "tif", "tiff", "csv"]
    static let largestRecipeBytes = 200_000                     // the server takes a request of at most 256 KB
    static let leavingAnswerSeconds = 1.0                       // how long the page has to say whether it has changes
    static let saveStartSeconds = 3.0                           // how long a save asked for on closing has to reach its panel
    static let readyAnywaySeconds = 4.0                         // take the splash away even if the page has not spoken
    static let reloadsAllowed = 3                               // times the page is started again after its process died
    static let messageName = "chalkmap"
    static let themeKey = "theme"                               // the page's theme preference, kept for the next launch's splash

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
    /// What a file chooser that comes up is for, when not a map ("table": figures to import; "layer": a layer of the
    /// user's own), and until when. The page says so just before it asks for the chooser; should none follow, the
    /// word must not be left to mark some later chooser.
    private var choosing: (what: String, until: Date)?
    private static let choosingHolds = 2.0
    private var unheard: [String] = []                          // `--page-test`: what the page said before the script was there to hear
    private let muted: Bool                                     // `--page-test`: hears the page, tells it nothing, does nothing
    private let web: EditorView
    private let holder = NSView()                               // the page, and the splash over it while the program starts
    private var splash: Splash?
    private var home: URL?                                      // the editor's address, once its server is up
    private var savings: [ObjectIdentifier: Saving] = [:]
    private var waitingToOpen: [URL] = []
    private var waitingData: [URL] = []                         // data handed over before the page could take it
    private var documentFile: URL?                              // where the recipe on screen was opened from or saved to
    private var offers: [Int: URL] = [:]                        // files handed to the page to open, by the number given with each
    private var lastOffer = 0
    private var chosen: URL?                                    // the file picked in the page's own Open panel
    private var saveElsewhere = true                            // the next recipe save asks where, even if the file is known
    private var lastExport: URL?                                // the picture or PDF saved last, to show in the Finder
    private var printing: PDFDocument?                          // kept while the print panel is up
    private let recent: RecentFiles
    private var afterSaving: Leaving?                           // the next recipe save is the one chosen in the question
    private var asking = false                                  // the closing question is on its way or on screen
    private(set) var mayClose = false                           // the user has settled what happens to unsaved changes
    private var serverGone = false                              // the server ended: the window is closing, staying is not offered
    private(set) var question: NSAlert?                         // the question about unsaved changes, while it is on screen (for ShellTest.swift)
    private var reloads = 0

    /// The window comes up at once, showing the splash; `load` then brings the editor in beneath it.
    /// `testing` is for `--page-test` and `--shell-test`: the page starts with nothing remembered and keeps
    /// nothing. `muted` is for `--page-test`: the shell stands aside, so a test script can play its part itself.
    init(inspectable: Bool, recent: RecentFiles, testing: Bool = false, muted: Bool = false) {
        self.recent = recent
        self.muted = muted
        let configuration = WKWebViewConfiguration()
        if testing { configuration.websiteDataStore = .nonPersistent() }
        web = EditorView(frame: NSRect(origin: .zero, size: Self.size), configuration: configuration)
        window = NSWindow(contentRect: web.frame, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        super.init()
        web.configuration.userContentController.add(self, name: Self.messageName)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.pinched = { [weak self] factor in self?.ask("zoomBy", factor) }
        web.recipeExtensions = Self.recipeExtensions
        web.isData = Self.isData
        web.dropped = { [weak self] files in self?.handOver(files) }
        web.registerForDraggedTypes([.fileURL])
        recent.changed = { [weak self] in self?.tellRecent() }
        if #available(macOS 13.3, *) { web.isInspectable = inspectable }
        let splash = Splash(name: Text.appName, tagline: Text.tagline, icon: NSApp.applicationIconImage)
        self.splash = splash
        holder.frame = web.frame
        web.autoresizingMask = [.width, .height]
        splash.frame = holder.bounds
        holder.addSubview(web)
        holder.addSubview(splash)
        window.title = Text.productName
        window.backgroundColor = Splash.background
        wear(UserDefaults.standard.string(forKey: Self.themeKey))      // as the page was last left; it says again once loaded
        window.contentView = holder
        window.contentMinSize = Self.minimumSize
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        if !testing { window.setFrameAutosaveName(Self.frameName) }   // remembers size and place between launches
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// Dresses the window as the page is: "light", "dark", or anything else to follow the system.
    private func wear(_ theme: String?) {
        switch theme {
        case "light": window.appearance = NSAppearance(named: .aqua)
        case "dark": window.appearance = NSAppearance(named: .darkAqua)
        default: window.appearance = nil
        }
    }

    /// Names the step of starting that is under way, on the splash.
    func say(_ step: String) {
        splash?.say(step)
    }

    /// Loads the editor from its server. `token` is the server's for this run: the page reads it from its address
    /// and sends it with every request (editor/static/api.js). `fragment` skips the first screen (for checking a build).
    func load(port: Int, token: String, fragment: String? = nil) {
        var address = URLComponents(string: "http://127.0.0.1:\(port)/")!
        address.queryItems = [URLQueryItem(name: "token", value: token)]        // editor/host.py TOKEN_PARAMETER
        address.fragment = fragment
        home = address.url
        if let home { web.load(URLRequest(url: home)) }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.readyAnywaySeconds) { [weak self] in self?.reveal() }
    }

    /// The page is drawn (or will not be): the splash gives way to it.
    private func reveal() {
        guard let splash else { return }
        self.splash = nil
        splash.finish { [weak self] in self?.window.makeFirstResponder(self?.web) }
    }

    /// The editor's address is known, so a file handed over can wait for the page instead of for the server.
    var loading: Bool { home != nil }

    func splashPicture() -> Data? {
        splash?.picture()
    }

    private func tellRecent() {
        ask("recent", recent.files.map(\.lastPathComponent), recent.keys)
    }

    // MARK: Talking with the page

    /// Runs `script` in the page as the body of an async function, with `arguments` as its variables.
    private func callPage(_ script: String, _ arguments: [String: Any] = [:], done: ((Result<Any, Error>) -> Void)? = nil) {
        web.callAsyncJavaScript(script, arguments: arguments, in: nil, in: .page, completionHandler: done)
    }

    /// Calls one of the functions the page offers a shell (`window.chalkmapEditor` in editor/static/app.js).
    private func ask(_ function: String, _ arguments: Any...) {
        if muted { return }
        callPage("if (window.chalkmapEditor) window.chalkmapEditor[name](...values)", ["name": function, "values": arguments])
    }

    func run(_ command: EditorCommand) {
        ask("run", command.rawValue)
    }

    /// Calls `ready` once the editor page has started (it offers `chalkmapEditor` from then on), looking again
    /// until it has. A page that never starts is the caller's to give up on.
    func whenPageIsUp(_ ready: @escaping () -> Void) {
        web.evaluateJavaScript("Boolean(window.chalkmapEditor)") { [weak self] value, _ in
            if value as? Bool == true { return ready() }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self?.whenPageIsUp(ready) }
        }
    }

    /// Runs a test script in the page as the body of an async function and gives what it returns, as text.
    /// The script finds what the page has told the shell so far in `backlog`, as JSON texts.
    func runTest(_ script: String, then done: @escaping (Result<String, Error>) -> Void) {
        callPage(script, ["backlog": unheard]) { result in
            done(result.map { $0 as? String ?? String(describing: $0) })
        }
    }

    /// Runs a script in the page as the body of an async function and gives what it returns (nil when it fails).
    func evaluate(_ script: String, then done: @escaping (Any?) -> Void) {
        callPage(script) { result in done(try? result.get()) }
    }

    /// Clicks a control of the page by its id. For `--check`, which has no mouse.
    func press(_ id: String) {
        callPage("document.getElementById(id)?.click()", ["id": id])
    }

    func allows(_ command: EditorCommand) -> Bool {
        state.can[command.needs] == true
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let text = message.body as? String, let data = text.data(using: .utf8),
              let news = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { return }
        heard?(text)
        if muted {                                              // a test script hears the page and answers it; the shell does nothing
            unheard.append(text)
            callPage("window.pageTestHeard?.(JSON.parse(text))", ["text": text])
            return
        }
        guard follow(news) else { return }                      // news of a kind this shell does not know
        if !state.ready { firstWord() }
    }

    /// Does what the page's news calls for (`tellHost` in editor/static/shell.js). False for news of a kind this shell does not know.
    private func follow(_ news: [String: Any]) -> Bool {
        switch news["kind"] as? String {
        case "actions": state.can = news["can"] as? [String: Bool] ?? [:]
        case "document": documentSaid(news)
        case "opened": fileOpened(news)
        case "choosing":                                        // the file chooser about to come up is for a table or a layer
            choosing = (news["what"] as? String).map { ($0, Date().addingTimeInterval(Self.choosingHolds)) }
        case "theme":                                           // the user's choice of light, dark or the system's
            let theme = news["theme"] as? String
            UserDefaults.standard.set(theme, forKey: Self.themeKey)
            wear(theme)
        case "saving": saveElsewhere = news["elsewhere"] as? Bool ?? true      // a recipe is on its way: Save, or Save As
        case "print": printSheet(news)
        case "copy": copyPicture(news)
        case "reveal": if let file = lastExport { NSWorkspace.shared.activateFileViewerSelecting([file]) }
        case "chooseData": chooseData()                         // the page's own button for adding data
        case "quit": NSApp.terminate(nil)                       // the terms were not agreed to: the program closes
        case "openRecent": if let index = news["index"] as? Int, recent.files.indices.contains(index) { open(file: recent.files[index]) }
        case "unsaved": unsavedSaid()
        case "help": NSApp.sendAction(#selector(AppDelegate.showHelp(_:)), to: nil, from: nil)     // the page's own way to the help
        default: return false
        }
        return true
    }

    private func documentSaid(_ news: [String: Any]) {
        state.documentName = news["name"] as? String
        state.edited = news["edited"] as? Bool ?? false
        state.started = news["started"] as? Bool ?? false
        showDocument()
    }

    /// A file is now the map on screen. Which one is known for certain or not at all: by the number this shell
    /// gave with it, or as the one just picked in the page's Open panel. Left unknown, Save asks where to write;
    /// a guess could write this map over another file of the same name.
    private func fileOpened(_ news: [String: Any]) {
        let name = news["name"] as? String
        let file = (news["offer"] as? Int).map { offers[$0] } ?? chosen
        documentFile = file.flatMap { $0.lastPathComponent == name ? $0 : nil }
        offers = [:]
        chosen = nil
        if let documentFile {
            recent.note(documentFile)
            ask("pictured", RecentFiles.key(of: documentFile.standardizedFileURL.path))
        }
        showDocument()
    }

    /// A new map or another file was asked for over unsaved changes.
    private func unsavedSaid() {
        if asking || window.attachedSheet != nil {
            ask("stay")
        } else {
            asking = true
            askAboutChanges(before: .replace)
        }
    }

    /// The page has spoken for the first time: its commands exist, and what waited for them is handed over.
    private func firstWord() {
        state.ready = true
        reveal()
        tellRecent()
        waitingToOpen.forEach(open(file:))
        waitingToOpen = []
        if !waitingData.isEmpty { addData(waitingData) }
        waitingData = []
    }

    /// The title bar says which file this is and, by the dot in the close button, whether it has changes.
    private func showDocument() {
        if state.documentName == nil { documentFile = nil }     // a new map: it has no file yet
        let named = documentFile.flatMap { $0.lastPathComponent == state.documentName ? $0 : nil }
        window.representedURL = named
        window.title = state.documentName ?? (state.started ? Text.untitled : Text.productName)
        window.isDocumentEdited = state.edited
    }

    // MARK: Printing

    /// The map as a picture on the clipboard, to paste into slides or a document: as PNG, and as an image for
    /// programs that take only TIFF.
    private func copyPicture(_ news: [String: Any]) {
        guard let text = news["png"] as? String, let data = Data(base64Encoded: text), let image = NSImage(data: data) else {
            return ask("say", Text.notCopied)
        }
        let board = NSPasteboard.general
        board.clearContents()
        board.writeObjects([image])
        board.setData(data, forType: .png)
        ask("say", Text.copied)
    }

    /// Prints the PDF the page hands over (`printMap` in editor/static/files.js), scaled down if the paper is smaller than the sheet.
    private func printSheet(_ news: [String: Any]) {
        guard window.attachedSheet == nil else { return ask("say", Text.notPrinted) }
        let settings = NSPrintInfo.shared.copy() as? NSPrintInfo ?? NSPrintInfo()
        settings.horizontalPagination = .fit
        settings.verticalPagination = .fit
        settings.isHorizontallyCentered = true
        settings.isVerticallyCentered = true
        guard let text = news["pdf"] as? String, let data = Data(base64Encoded: text), let document = PDFDocument(data: data),
              let operation = document.printOperation(for: settings, scalingMode: .pageScaleDownToFit, autoRotate: true) else {
            ask("say", Text.notPrinted)
            return warn(Text.cannotPrint, Text.printUnreadable)
        }
        operation.jobTitle = news["title"] as? String ?? Text.appName
        printing = document
        operation.runModal(for: window, delegate: self, didRun: #selector(printed(_:success:contextInfo:)), contextInfo: nil)
    }

    @objc private func printed(_ operation: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        printing = nil
        ask("say", success ? Text.sentToPrinter : Text.notPrinted)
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

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        reveal()
        warn(Text.cannotShow, error.localizedDescription)
    }

    /// The page's own process died: start it again, but not for ever if it keeps dying.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        reloads += 1
        state = PageState()
        if reloads > Self.reloadsAllowed { return warn(Text.cannotShow, Text.reopen) }
        if let home { webView.load(URLRequest(url: home)) }
    }

    /// The window shows the editor and nothing else: any other address goes to the user's browser.
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, let home else { return decisionHandler(.cancel) }
        let ours = url.scheme == "blob" || (url.scheme == home.scheme && url.host == home.host && url.port == home.port)
        if ours && muted && action.shouldPerformDownload { return decisionHandler(.cancel) }     // a test saves nothing
        if ours { return decisionHandler(action.shouldPerformDownload ? .download : .allow) }
        if url.scheme == "http" || url.scheme == "https" { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    // MARK: Questions the page asks

    /// The page's only question is whether to throw unsaved changes away (`mayLeave` in editor/static/shell.js).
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
        // The page says beforehand when the file it is after is a table of figures or a layer, not a map (`choosing`).
        let what = choosing.flatMap { Date() < $0.until ? $0.what : nil }
        choosing = nil
        let table = what != nil
        let panel = NSOpenPanel()
        switch what {
        case "table": panel.allowedContentTypes = [.commaSeparatedText, .tabSeparatedText, .plainText]
        case "layer": panel.allowedContentTypes = Self.layerExtensions.compactMap { UTType(filenameExtension: $0) }
        default: panel.allowedContentTypes = Self.recipeExtensions.compactMap { UTType(filenameExtension: $0) }
        }
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.beginSheetModal(for: window) { [weak self] response in
            if response == .OK && !table { self?.chosen = panel.urls.first }     // a table is never the map's own file
            completionHandler(response == .OK ? panel.urls : nil)
        }
    }

    // MARK: Adding data (the elevation model, the rivers: geomaps/packs.py)

    /// Whether a file handed over is data to add rather than a map: a zip, a .tif, or a folder.
    /// A map's own extension wins; a package (an application, a photo library) is not a folder of data.
    static func isData(_ file: URL) -> Bool {
        let kind = file.pathExtension.lowercased()
        if recipeExtensions.contains(kind) { return false }
        if dataExtensions.contains(kind) { return true }
        let values = try? file.resolvingSymlinksInPath().resourceValues(forKeys: [.isDirectoryKey, .isPackageKey])
        return values?.isDirectory == true && values?.isPackage != true
    }

    /// Files from the system or a drop: maps are opened, data is added.
    func handOver(_ files: [URL]) {
        files.filter { !Self.isData($0) }.forEach(open(file:))
        let data = files.filter(Self.isData)
        if !data.isEmpty { addData(data) }
    }

    /// Gives the page the files to add data from; it asks the server, and shows how it goes.
    func addData(_ files: [URL]) {
        guard state.ready else { return waitingData.append(contentsOf: files) }
        window.makeKeyAndOrderFront(nil)
        ask("addData", files.map(\.path))
    }

    /// The panel for choosing data to add: zips, .tifs and folders, several at once.
    func chooseData() {
        guard window.attachedSheet == nil else { return window.makeKeyAndOrderFront(nil) }
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.allowedContentTypes = [.zip, .tiff, .folder]
        panel.message = Text.chooseData
        panel.prompt = Text.addDataButton
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        panel.beginSheetModal(for: window) { [weak self] response in
            if response == .OK { self?.addData(panel.urls) }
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
            lastOffer += 1
            offers[lastOffer] = file
            ask("openRecipe", file.lastPathComponent, text, lastOffer)
        } catch {
            // A file that is gone is most likely one from the recent list: it should not be offered again.
            if !FileManager.default.fileExists(atPath: file.path) {
                recent.forget(file)
                return warn(Text.cannotOpen, Text.fileGone)
            }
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
            // A type the system has no declaration for (.chalkmap, until the packaged application declares it)
            // is not recognised in the name, and the panel would add the extension a second time.
            if type.isDynamic { panel.nameFieldStringValue = (suggestedFilename as NSString).deletingPathExtension }
        }
        let isRecipe = (suggestedFilename as NSString).pathExtension == Self.recipeExtension
        let then = isRecipe ? afterSaving : nil
        let elsewhere = saveElsewhere
        if isRecipe {                                           // these belong to this one save from here on
            afterSaving = nil
            saveElsewhere = true
        }
        /// Where the download is written until it is complete, or nil (and the page told) if that cannot be arranged.
        let begin: (URL) -> URL? = { [weak self] destination in
            guard let self else { return nil }
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent("chalkmap-\(UUID().uuidString)")
            do {
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            } catch {
                self.failed(error)
                self.notSaved(then)
                return nil
            }
            let temporary = folder.appendingPathComponent(destination.lastPathComponent)
            self.savings[ObjectIdentifier(download)] = Saving(temporary: temporary, destination: destination,
                                                              isRecipe: isRecipe, then: then)
            return temporary
        }
        // Save, for a map that has a file: written over that file without asking where.
        if isRecipe, !elsewhere, let file = documentFile, file.pathExtension == Self.recipeExtension, file.lastPathComponent == suggestedFilename {
            return completionHandler(begin(file))
        }
        panel.beginSheetModal(for: window) { [weak self] answer in
            guard answer == .OK, let destination = panel.url else {
                self?.ask("say", Text.notSaved)
                self?.notSaved(then)
                return completionHandler(nil)
            }
            completionHandler(begin(destination))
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
            failed(error)
            return notSaved(saving.then)
        }
        let name = saving.destination.lastPathComponent
        guard saving.isRecipe else {
            lastExport = saving.destination
            return ask("exported", name)
        }
        documentFile = saving.destination
        recent.note(saving.destination)
        ask("saved", name)                                      // the page now counts its changes as kept
        ask("pictured", RecentFiles.key(of: saving.destination.standardizedFileURL.path))
        switch saving.then {
        case .close: close()
        case .replace: ask("proceed")
        case nil: break
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let saving = savings.removeValue(forKey: ObjectIdentifier(download)) {
            try? FileManager.default.removeItem(at: saving.temporary.deletingLastPathComponent())
            notSaved(saving.then)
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
        closeOrAsk()
    }

    /// The server ended unexpectedly: the window closes, whatever is on screen. Saving goes through the page
    /// and this shell, not the server, so changes not yet saved are still asked about, with no way to stay.
    func closeAfterLoss() {
        serverGone = true
        if window.isMiniaturized { window.deminiaturize(nil) }
        if let sheet = window.attachedSheet { window.endSheet(sheet) }         // a panel or question left open
        // Ending it may itself bring the question back (a save panel called off): asked once, after it has had its say.
        DispatchQueue.main.async { [weak self] in
            guard let self, !self.asking, !self.mayClose else { return }
            self.asking = true
            self.closeOrAsk()
        }
    }

    /// Closes, or asks about the changes first if the page has any.
    private func closeOrAsk() {
        var answered = false
        let decide: (Bool) -> Void = { [weak self] edited in
            guard let self, !answered else { return }
            answered = true
            if edited { self.askAboutChanges(before: .close) } else { self.close() }
        }
        callPage("return window.chalkmapEditor ? window.chalkmapEditor.leaving() : false") { [weak self] result in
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
        if !serverGone { alert.addButton(withTitle: Text.cancel) }
        alert.addButton(withTitle: Text.dontSave)
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        question = alert
        alert.beginSheetModal(for: window) { [weak self] answer in
            guard let self else { return }
            if self.question === alert { self.question = nil }
            self.asking = false
            // Once the server is gone there are two buttons, the second being Don't Save. (A question ended
            // because the server went is neither: it is asked again.)
            let answer = self.serverGone && answer == .alertSecondButtonReturn ? .alertThirdButtonReturn : answer
            switch answer {
            case .alertFirstButtonReturn:
                guard self.allows(.save) else {
                    self.notSaved(leaving)
                    return self.ask("say", Text.busyNotSaved)
                }
                self.afterSaving = leaving
                self.run(.save)
                // If the save never reaches its panel, a later, ordinary save must not close the window or replace the map.
                DispatchQueue.main.asyncAfter(deadline: .now() + Self.saveStartSeconds) { [weak self] in
                    guard let self, let then = self.afterSaving else { return }
                    self.afterSaving = nil
                    self.notSaved(then)
                }
            case .alertThirdButtonReturn:
                if leaving == .close { self.close() } else { self.ask("proceed") }
            default:
                if leaving == .replace { self.ask("stay") }
            }
        }
    }

    /// A save chosen in the closing question did not happen. The page keeps its map and the window stays,
    /// except once the server is gone: then the question comes again, so that the program still ends.
    private func notSaved(_ then: Leaving?) {
        if then == .replace { ask("stay") }
        guard then == .close, serverGone, !asking else { return }
        asking = true
        DispatchQueue.main.async { [weak self] in self?.askAboutChanges(before: .close) }
    }

    private func close() {
        asking = false
        mayClose = true
        window.close()
    }
}
