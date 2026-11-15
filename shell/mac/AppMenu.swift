import AppKit

/// What the menus can ask of the editor page. The raw value is the command's name on the page
/// (`geomapsEditor.run` in editor/static/app.js); `needs` is the page's word for what must be allowed.
enum EditorCommand: String, CaseIterable {
    case new, open, save, exportPng, exportPdf, refresh, zoomIn, zoomOut, zoomFit

    var needs: String {
        switch self {
        case .new: return "fresh"
        case .open: return "open"
        case .save: return "save"
        case .exportPng, .exportPdf: return "export"
        case .refresh: return "refresh"
        case .zoomIn, .zoomOut, .zoomFit: return "view"
        }
    }
}

/// The menu bar: everything the page's buttons do, with the keys a Mac user reaches for, and the
/// Edit menu without which the text boxes in the page get no Copy, Paste or Undo.
enum AppMenu {
    static let editorAction = #selector(AppDelegate.runEditorCommand(_:))

    static func build() -> NSMenu {
        let bar = NSMenu()
        bar.addItem(submenu(Text.appName, [
            item("關於「\(Text.appName)」", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            item("隱藏「\(Text.appName)」", #selector(NSApplication.hide(_:)), "h"),
            item("隱藏其他", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item("顯示全部", #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item("結束「\(Text.appName)」", #selector(NSApplication.terminate(_:)), "q"),
        ]))
        bar.addItem(submenu("檔案", [
            editor("新圖", .new, "n"),
            editor("開啟配方⋯", .open, "o"),
            .separator(),
            editor("儲存配方⋯", .save, "s"),
            .separator(),
            editor("匯出 PNG⋯", .exportPng, "e"),
            editor("匯出 PDF⋯", .exportPdf, "e", [.command, .shift]),
            .separator(),
            item("關閉視窗", #selector(NSWindow.performClose(_:)), "w"),
        ]))
        bar.addItem(submenu("編輯", [
            item("還原", Selector(("undo:")), "z"),
            item("重做", Selector(("redo:")), "z", [.command, .shift]),
            .separator(),
            item("剪下", #selector(NSText.cut(_:)), "x"),
            item("拷貝", #selector(NSText.copy(_:)), "c"),
            item("貼上", #selector(NSText.paste(_:)), "v"),
            item("全選", #selector(NSText.selectAll(_:)), "a"),
        ]))
        bar.addItem(submenu("顯示方式", [
            editor("放大", .zoomIn, "+"),
            editor("縮小", .zoomOut, "-"),
            editor("完整範圍", .zoomFit, "0"),
            .separator(),
            editor("更新預覽", .refresh, "r"),
            .separator(),
            item("進入全螢幕", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ]))
        let window = submenu("視窗", [
            item("縮到最小", #selector(NSWindow.performMiniaturize(_:)), "m"),
            item("縮放", #selector(NSWindow.performZoom(_:))),
        ])
        bar.addItem(window)
        NSApp.windowsMenu = window.submenu
        return bar
    }

    /// The command a menu item stands for, if it is one of the editor's.
    static func command(of item: NSMenuItem) -> EditorCommand? {
        (item.representedObject as? String).flatMap(EditorCommand.init(rawValue:))
    }

    private static func submenu(_ title: String, _ items: [NSMenuItem]) -> NSMenuItem {
        let menu = NSMenu(title: title)
        items.forEach(menu.addItem)
        let holder = NSMenuItem(title: title, action: nil, keyEquivalent: "")
        holder.submenu = menu
        return holder
    }

    private static func item(_ title: String, _ action: Selector, _ key: String = "", _ modifiers: NSEvent.ModifierFlags = .command) -> NSMenuItem {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: key)
        item.keyEquivalentModifierMask = modifiers
        return item
    }

    private static func editor(_ title: String, _ command: EditorCommand, _ key: String, _ modifiers: NSEvent.ModifierFlags = .command) -> NSMenuItem {
        let item = item(title, editorAction, key, modifiers)
        item.representedObject = command.rawValue
        return item
    }
}
