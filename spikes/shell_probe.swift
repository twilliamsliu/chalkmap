// Spike: opens the running editor in a WKWebView and records what works there and what does not.
//
//     swiftc -swift-version 5 -O spikes/shell_probe.swift -o OUT/shell_probe
//     OUT/shell_probe http://127.0.0.1:8765/#taiwan OUT/report.json OUT/snapshot.png ["script to run before the picture"]
//
// It is not the application shell. It answers, before that is designed: do the page's colours and
// scripts work in Safari's engine, and what happens to saving, exporting and opening a file.
import AppKit
import WebKit

let recorder = """
(() => {
  const post = (kind, text) => window.webkit.messageHandlers.probe.postMessage({ kind, text: String(text) });
  window.addEventListener("error", (e) => post("error", `${e.message} @ ${e.filename}:${e.lineno}`));
  window.addEventListener("unhandledrejection", (e) => post("error", `rejection: ${e.reason}`));
  const original = console.error;
  console.error = (...args) => { post("console.error", args.join(" ")); original.apply(console, args); };
})();
"""

let features = """
(() => {
  const colour = (selector) => { const node = document.querySelector(selector); return node ? getComputedStyle(node).backgroundColor : null; };
  let storage = true;
  try { localStorage.setItem("probe", "1"); localStorage.removeItem("probe"); } catch (error) { storage = String(error); }
  return {
    userAgent: navigator.userAgent,
    oklch: CSS.supports("color", "oklch(50% 0.1 20)"),
    colorMix: CSS.supports("color", "color-mix(in oklch, red 50%, blue)"),
    gestureEvents: "ongesturestart" in window,
    pointerEvents: "onpointerdown" in window,
    localStorage: storage,
    devicePixelRatio: window.devicePixelRatio,
    viewport: [window.innerWidth, window.innerHeight],
    status: document.getElementById("status").textContent,
    message: document.getElementById("message").textContent,
    previewDrawn: (document.getElementById("preview").src || "").startsWith("data:image/png"),
    railBackground: colour(".rail"), deskBackground: colour(".desk"), strongButton: colour(".button-strong"),
    exportDisabled: document.getElementById("export-png").disabled, exportWhy: document.getElementById("export-png").title,
    openDisabled: document.getElementById("open-recipe").disabled, saveDisabled: document.getElementById("save-recipe").disabled,
    groupsOpen: [...document.querySelectorAll("#controls details")].filter((d) => d.open).length,
    cursorOnButton: getComputedStyle(document.querySelector(".button")).cursor,
    selectableChrome: getComputedStyle(document.querySelector(".masthead-title")).webkitUserSelect,
  };
})()
"""

final class Probe: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler, WKDownloadDelegate {
    private let address: URL
    private let reportFile: URL
    private let snapshotFile: URL
    private var window: NSWindow!
    private var web: WKWebView!
    private var events: [String] = []
    private var report: [String: Any] = [:]
    private var waited = 0.0
    private var before: String?

    init(address: URL, reportFile: URL, snapshotFile: URL, before: String? = nil) {
        self.before = before
        self.address = address
        self.reportFile = reportFile
        self.snapshotFile = snapshotFile
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let configuration = WKWebViewConfiguration()
        configuration.userContentController.addUserScript(WKUserScript(source: recorder, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        configuration.userContentController.add(self, name: "probe")
        web = WKWebView(frame: NSRect(x: 0, y: 0, width: 1280, height: 820), configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        window = NSWindow(contentRect: web.frame, styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        window.title = "shell probe"
        window.contentView = web
        window.center()
        window.orderFront(nil)
        web.load(URLRequest(url: address))
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        if let body = message.body as? [String: String] { events.append("page \(body["kind"] ?? "?"): \(body["text"] ?? "")") }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        events.append("loaded")
        waitForDrawing()
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        events.append("load failed: \(error.localizedDescription)")
        finish()
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let scheme = action.request.url?.scheme ?? "?"
        events.append("navigation asked: scheme=\(scheme) download=\(action.shouldPerformDownload)")
        decisionHandler(action.shouldPerformDownload ? .download : .allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        events.append("became a download")
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String,
                  completionHandler: @escaping (URL?) -> Void) {
        events.append("download wants a place: name=\(suggestedFilename) type=\(response.mimeType ?? "?") bytes=\(response.expectedContentLength)")
        completionHandler(nil)                                    // the probe saves nothing
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping ([URL]?) -> Void) {
        events.append("file chooser asked")
        completionHandler(nil)
    }

    // The page draws on its own once loaded with #taiwan; poll until the preview has a picture.
    private func waitForDrawing() {
        web.evaluateJavaScript("(document.getElementById('preview').src || '').startsWith('data:image/png') || !document.getElementById('message').hidden") { result, _ in
            if (result as? Bool) == true || self.waited > 40 { return self.inspect() }
            self.waited += 0.3
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { self.waitForDrawing() }
        }
    }

    // Runs the caller's script, if any, and gives the page a moment to show its effect before the picture.
    private func inspect() {
        guard let script = before else { return picture() }
        before = nil
        web.evaluateJavaScript(script) { result, error in
            self.report["script"] = result ?? "failed: \(error?.localizedDescription ?? "nothing returned")"
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.45) { self.picture() }
        }
    }

    private func picture() {
        report["secondsUntilDrawn"] = waited
        web.evaluateJavaScript(features) { result, error in
            self.report["features"] = result ?? "failed: \(error?.localizedDescription ?? "?")"
            self.web.takeSnapshot(with: nil) { image, _ in
                if let tiff = image?.tiffRepresentation, let png = NSBitmapImageRep(data: tiff)?.representation(using: .png, properties: [:]) {
                    try? png.write(to: self.snapshotFile)
                }
                self.press(["save-recipe", "export-png", "open-recipe"])
            }
        }
    }

    // Clicks each control from script and leaves time for whatever the engine does about it.
    private func press(_ controls: [String]) {
        guard let control = controls.first else { return finish() }
        events.append("pressed \(control)")
        web.evaluateJavaScript("document.getElementById('\(control)').click()") { _, _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) { self.press(Array(controls.dropFirst())) }
        }
    }

    private func finish() {
        report["events"] = events
        if let data = try? JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys]) {
            try? data.write(to: reportFile)
        }
        NSApp.terminate(nil)
    }
}

let arguments = CommandLine.arguments
guard arguments.count == 4 || arguments.count == 5, let address = URL(string: arguments[1]) else {
    FileHandle.standardError.write("usage: shell_probe URL REPORT.json SNAPSHOT.png\n".data(using: .utf8)!)
    exit(2)
}
let probe = Probe(address: address, reportFile: URL(fileURLWithPath: arguments[2]), snapshotFile: URL(fileURLWithPath: arguments[3]),
                  before: arguments.count == 5 ? arguments[4] : nil)
let application = NSApplication.shared
application.setActivationPolicy(.accessory)                       // no Dock icon, and it does not take the keyboard
application.delegate = probe
application.run()
