import AppKit

/// Scenarios of the shell's own part, acted out against the real page and server (`--shell-test NAME`):
/// closing the window, and the server ending under it. Unlike `--page-test`, the shell does here all it
/// always does; the scenario only presses the buttons of its questions, as a user would, and checks what
/// was asked and what came of it. Prints "shell-test: ok" or "shell-test: FAIL why", and quits.
/// tests/page/run.py runs every one, each in a program of its own, after the page's tests.
@MainActor
final class ShellTest {
    static let names = scenarios.map(\.name)
    private static let patience = 60.0                          // seconds any one thing is waited for
    private static let wholePatience = 240.0
    private static let scenarios: [(name: String, act: (ShellTest) async throws -> Void)] = [
        ("the menu bar offers every command of the page once, each key once", { try await $0.menuBar() }),
        ("closing a map with no changes closes at once", { try await $0.closingUnchanged() }),
        ("closing a changed map asks, and Cancel keeps it", { try await $0.closingChanged() }),
        ("the server ending with no changes closes after saying so", { try await $0.lostUnchanged() }),
        ("the server ending with changes asks Save or Don't Save, with no Cancel", { try await $0.lostDontSave() }),
        ("the server ending, a map from a file is saved over it and the window closes", { try await $0.lostSavedToFile() }),
        ("the server ending, a save called off in its panel is asked about again", { try await $0.lostSaveCalledOff() }),
        ("the server ending while the question is up asks again without Cancel", { try await $0.lostWhileAsking() }),
    ]

    private struct Failure: Error { let why: String }

    private let name: String
    private let editor: EditorWindow
    private let loseServer: () -> Void
    private let lossAlert: () -> NSAlert?
    private var drawings = 0                                    // the page's count of drawings come back, last seen

    init(_ name: String, editor: EditorWindow, loseServer: @escaping () -> Void, lossAlert: @escaping () -> NSAlert?) {
        self.name = name
        self.editor = editor
        self.loseServer = loseServer
        self.lossAlert = lossAlert
    }

    func run() {
        guard let scenario = Self.scenarios.first(where: { $0.name == name }) else { return finish("no such scenario: \(name)") }
        DispatchQueue.main.asyncAfter(deadline: .now() + Self.wholePatience) { [weak self] in self?.finish("not finished after \(Int(Self.wholePatience)) seconds") }
        Task { @MainActor in
            do {
                try await scenario.act(self)
                finish(nil)
            } catch let failure as Failure {
                finish(failure.why)
            } catch {
                finish(String(describing: error))
            }
        }
    }

    private func finish(_ why: String?) {
        FileHandle.standardOutput.write(("shell-test: " + (why.map { "FAIL \($0)" } ?? "ok") + "\n").data(using: .utf8)!)
        exit(why == nil ? 0 : 1)
    }

    // MARK: The scenarios

    /// Every command the page offers a shell has one menu item, and no two items answer to the same keys.
    /// The whole bar is printed too ("menus: ..."), to compare one build's with another's.
    private func menuBar() async throws {
        let items = (NSApp.mainMenu?.items ?? []).flatMap { top in (top.submenu?.items ?? []).map { (top.title, $0) } }
        let commands = items.compactMap { AppMenu.command(of: $0.1) }
        let missing = EditorCommand.allCases.filter { command in commands.filter { $0 == command }.count != 1 }
        if !missing.isEmpty { throw Failure(why: "not offered exactly once: \(missing)") }
        let keys = items.filter { !$0.1.keyEquivalent.isEmpty }.map { "\($0.1.keyEquivalentModifierMask.rawValue) \($0.1.keyEquivalent)" }
        if Set(keys).count != keys.count { throw Failure(why: "two items answer to the same keys: \(keys.sorted())") }
        let described = items.map { menu, item in
            item.isSeparatorItem ? "\(menu) ---" : "\(menu) \(item.title) [\(item.keyEquivalentModifierMask.rawValue) \(item.keyEquivalent)] "
                + "\(item.action.map(NSStringFromSelector) ?? "-") \(item.representedObject as? String ?? "") \(item.submenu?.delegate != nil)"
        }
        FileHandle.standardOutput.write(("menus: " + described.joined(separator: " | ") + "\n").data(using: .utf8)!)
    }

    private func closingUnchanged() async throws {
        try await startMap()
        editor.requestClose()
        try await expectClosed()
    }

    private func closingChanged() async throws {
        try await startMap()
        try await change()
        editor.requestClose()
        try await expectQuestion([Text.save, Text.cancel, Text.dontSave])
        try answer(Text.cancel)
        try await until("the question to go") { self.editor.question == nil }
        try await settle()
        if !editor.window.isVisible || editor.mayClose { throw Failure(why: "Cancel closed the window") }
        editor.requestClose()
        try await expectQuestion([Text.save, Text.cancel, Text.dontSave])
        try answer(Text.dontSave)
        try await expectClosed()
    }

    private func lostUnchanged() async throws {
        try await startMap()
        try await loseTheServer()
        try await expectClosed()
        if editor.question != nil { throw Failure(why: "asked about changes there were none of") }
    }

    private func lostDontSave() async throws {
        try await startMap()
        try await change()
        try await loseTheServer()
        try await expectQuestion([Text.save, Text.dontSave])
        try answer(Text.dontSave)
        try await expectClosed()
    }

    private func lostSavedToFile() async throws {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("shell-test-\(UUID().uuidString).chalkmap")
        defer { try? FileManager.default.removeItem(at: file) }
        try #"{"title": "殼層測試"}"#.write(to: file, atomically: true, encoding: .utf8)
        try await skipWelcome()
        editor.handOver([file])
        try await until("the file to be the map") { self.editor.state.documentName == file.lastPathComponent && self.editor.allows(.save) }
        drawings = (await page("return Number(document.getElementById('page').dataset.drawn || 0)") as? Int) ?? 0
        let before = try String(contentsOf: file, encoding: .utf8)
        try await change()
        try await loseTheServer()
        try await expectQuestion([Text.save, Text.dontSave])
        try answer(Text.save)
        try await expectClosed()
        let after = try String(contentsOf: file, encoding: .utf8)
        guard after != before, let data = after.data(using: .utf8),
              let saved = try JSONSerialization.jsonObject(with: data) as? [String: Any], saved["title"] as? String == "殼層測試",
              saved["canvas"] is [String: Any] else { throw Failure(why: "the file was not saved with the change: \(after.prefix(200))") }   // a map opens on the canvas: the zoom moved it
    }

    private func lostSaveCalledOff() async throws {
        try await startMap()
        try await change()
        try await loseTheServer()
        try await expectQuestion([Text.save, Text.dontSave])
        try answer(Text.save)
        try await until("the save panel") { self.editor.window.attachedSheet is NSSavePanel }
        if let panel = editor.window.attachedSheet { editor.window.endSheet(panel, returnCode: .cancel) }
        try await expectQuestion([Text.save, Text.dontSave])
        try answer(Text.dontSave)
        try await expectClosed()
    }

    private func lostWhileAsking() async throws {
        try await startMap()
        try await change()
        editor.requestClose()
        try await expectQuestion([Text.save, Text.cancel, Text.dontSave])
        let first = editor.question
        try await loseTheServer()
        try await until("a new question") { self.editor.question != nil && self.editor.question !== first }
        try await expectQuestion([Text.save, Text.dontSave])
        try answer(Text.dontSave)
        try await expectClosed()
    }

    // MARK: Steps

    /// The first screen is up, with nothing in front of it: the terms are agreed to in the test's own folder (tests/page/run.py).
    private func skipWelcome() async throws {
        try await untilPage("the first screen", "return Boolean(window.chalkmapEditor && document.querySelector('[data-template=\"density\"]'))")
        _ = await page("const later = document.getElementById('tour-later'); if (later && later.offsetParent) later.click(); return true")
    }

    private func startMap() async throws {
        try await skipWelcome()
        _ = await page("document.querySelector('[data-template=\"density\"]').click(); document.getElementById('start-template').click(); return true")
        try await untilDrawn("the first drawing")
    }

    /// The map moved, as a pinch would: the page counts it a change once it is drawn.
    private func change() async throws {
        _ = await page("window.chalkmapEditor.zoomBy(1.5); return true")
        try await untilDrawn("the drawing of the change")
        try await until("the change to be known") { self.editor.state.edited }
    }

    /// The server's process is killed, as a crash would end it. What the shell says of it is answered. That is
    /// said in a modal alert, which holds the main thread in a loop of its own where this scenario's waiting does
    /// not run: a timer that runs in every loop answers it, and notes what it said.
    private func loseTheServer() async throws {
        var said: (String, [String])?
        let shown = lossAlert
        let watch = Timer(timeInterval: 0.1, repeats: true) { timer in
            guard let alert = shown() else { return }
            said = (alert.messageText, alert.buttons.map(\.title))
            timer.invalidate()
            alert.buttons.first?.performClick(nil)
        }
        RunLoop.main.add(watch, forMode: .common)
        loseServer()
        try await until("word that the server ended, answered") { said != nil && self.lossAlert() == nil }
        if let said, said.0 != Text.stoppedUnexpectedly || said.1 != [Text.ok] {
            throw Failure(why: "said \(said.0) with \(said.1)")
        }
    }

    private func expectQuestion(_ buttons: [String]) async throws {
        try await until("the question about unsaved changes") { self.editor.question != nil }
        let shown = editor.question?.buttons.map(\.title) ?? []
        if shown != buttons { throw Failure(why: "the question offered \(shown), not \(buttons)") }
    }

    private func answer(_ title: String) throws {
        guard let button = editor.question?.buttons.first(where: { $0.title == title }) else { throw Failure(why: "no \(title) to press") }
        button.performClick(nil)
    }

    private func expectClosed() async throws {
        try await until("the window to close") { self.editor.mayClose && !self.editor.window.isVisible }
    }

    /// A moment for anything that would follow, so that "nothing happened" is seen and not assumed.
    private func settle() async throws {
        try await Task.sleep(nanoseconds: 1_500_000_000)
    }

    private func untilDrawn(_ what: String) async throws {
        let seen = drawings
        try await untilPage(what, """
            const page = document.getElementById("page");
            return Number(page.dataset.drawn || 0) > \(seen) && page.dataset.due !== "true" && page.dataset.busy !== "true"
            """)
        drawings = (await page("return Number(document.getElementById('page').dataset.drawn || 0)") as? Int) ?? seen + 1
        try await until("the page to be free") { self.editor.allows(.save) }
    }

    private func until(_ what: String, _ ok: @escaping () -> Bool) async throws {
        let end = Date().addingTimeInterval(Self.patience)
        while !ok() {
            if Date() > end { throw Failure(why: "waited in vain for \(what)") }
            try await Task.sleep(nanoseconds: 100_000_000)
        }
    }

    private func untilPage(_ what: String, _ script: String) async throws {
        let end = Date().addingTimeInterval(Self.patience)
        while await page(script) as? Bool != true {
            if Date() > end { throw Failure(why: "waited in vain for \(what)") }
            try await Task.sleep(nanoseconds: 200_000_000)
        }
    }

    private func page(_ script: String) async -> Any? {
        await withCheckedContinuation { done in editor.evaluate(script) { done.resume(returning: $0) } }
    }
}
