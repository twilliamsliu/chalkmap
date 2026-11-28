import AppKit

/// What the menus can ask of the editor page. The raw value is the command's name on the page
/// (`geomapsEditor.run` in editor/static/app.js); `needs` is the page's word for what must be allowed.
enum EditorCommand: String, CaseIterable {
    case new, open, save, saveAs, exportPng, exportPdf, copyPicture, print, undo, redo, refresh, zoomIn, zoomOut, zoomFit, settings, togglePanel, focus, tour, packs

    var needs: String {
        switch self {
        case .new: return "fresh"
        case .open: return "open"
        case .save, .saveAs: return "save"
        case .exportPng, .exportPdf, .copyPicture, .print: return "export"
        case .undo: return "undo"
        case .redo: return "redo"
        case .refresh: return "refresh"
        case .zoomIn, .zoomOut, .zoomFit: return "view"
        case .settings: return "settings"
        case .togglePanel: return "panel"
        case .focus: return "focus"
        case .tour: return "tour"
        case .packs: return "packs"
        }
    }
}

/// The "Open Recent" menu, filled each time it is opened.
final class RecentMenu: NSObject, NSMenuDelegate {
    static let open = #selector(AppDelegate.openRecent(_:))
    static let clear = #selector(AppDelegate.clearRecent(_:))

    private let recent: RecentFiles

    init(_ recent: RecentFiles) {
        self.recent = recent
    }

    func menuNeedsUpdate(_ menu: NSMenu) {
        menu.removeAllItems()
        for file in recent.files {
            let item = NSMenuItem(title: file.deletingPathExtension().lastPathComponent, action: Self.open, keyEquivalent: "")
            item.representedObject = file
            item.toolTip = file.path
            menu.addItem(item)
        }
        if !recent.files.isEmpty { menu.addItem(.separator()) }
        menu.addItem(NSMenuItem(title: "清除選單", action: Self.clear, keyEquivalent: ""))
    }
}

/// The menu bar: everything the page's buttons do, with the keys a Mac user reaches for.
enum AppMenu {
    static let editorAction = #selector(AppDelegate.runEditorCommand(_:))

    static func build(recent: RecentMenu) -> NSMenu {
        let bar = NSMenu()
        [applicationMenu(), fileMenu(recent: recent), editMenu(), viewMenu()].forEach(bar.addItem)
        let window = windowMenu()
        bar.addItem(window)
        NSApp.windowsMenu = window.submenu
        let help = helpMenu()
        bar.addItem(help)
        NSApp.helpMenu = help.submenu
        return bar
    }

    private static func applicationMenu() -> NSMenuItem {
        submenu(Text.appName, [
            item("關於「\(Text.appName)」", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            editor("設定⋯", .settings, ","),
            .separator(),
            item("隱藏「\(Text.appName)」", #selector(NSApplication.hide(_:)), "h"),
            item("隱藏其他", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
            item("顯示全部", #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item("結束「\(Text.appName)」", #selector(NSApplication.terminate(_:)), "q"),
        ])
    }

    private static func fileMenu(recent: RecentMenu) -> NSMenuItem {
        let recents = submenu("打開最近使用過的檔案", [])
        recents.submenu?.delegate = recent
        return submenu("檔案", [
            editor("新增", .new, "n"),
            editor("打開⋯", .open, "o"),
            recents,
            .separator(),
            item("加裝圖資⋯", #selector(AppDelegate.addData(_:))),
            editor("圖資管理⋯", .packs, ""),
            .separator(),
            editor("儲存", .save, "s"),
            editor("另存新檔⋯", .saveAs, "s", [.command, .shift]),
            .separator(),
            editor("匯出 PNG⋯", .exportPng, "e"),
            editor("匯出 PDF⋯", .exportPdf, "e", [.command, .shift]),
            editor("複製圖片", .copyPicture, "c", [.command, .shift]),
            .separator(),
            editor("列印⋯", .print, "p"),
            .separator(),
            item("關閉視窗", #selector(NSWindow.performClose(_:)), "w"),
        ])
    }

    /// Undo and Redo go to the page, which undoes typing in a text box and a change to the map anywhere else.
    private static func editMenu() -> NSMenuItem {
        submenu("編輯", [
            editor("還原", .undo, "z"),
            editor("重做", .redo, "z", [.command, .shift]),
            .separator(),
            item("剪下", #selector(NSText.cut(_:)), "x"),
            item("拷貝", #selector(NSText.copy(_:)), "c"),
            item("貼上", #selector(NSText.paste(_:)), "v"),
            item("全選", #selector(NSText.selectAll(_:)), "a"),
        ])
    }

    private static func viewMenu() -> NSMenuItem {
        submenu("顯示方式", [
            editor("放大", .zoomIn, "+"),
            editor("縮小", .zoomOut, "-"),
            editor("完整範圍", .zoomFit, "0"),
            .separator(),
            editor("更新預覽", .refresh, "r"),
            .separator(),
            editor("顯示或隱藏設定面板", .togglePanel, "i", [.command, .option]),
            editor("專注模式", .focus, "f", [.command, .shift]),
            .separator(),
            item("進入全螢幕", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control]),
        ])
    }

    private static func windowMenu() -> NSMenuItem {
        submenu("視窗", [
            item("縮到最小", #selector(NSWindow.performMiniaturize(_:)), "m"),
            item("縮放", #selector(NSWindow.performZoom(_:))),
        ])
    }

    private static func helpMenu() -> NSMenuItem {
        submenu("輔助說明", [
            item(Text.help, #selector(AppDelegate.showHelp(_:)), "?"),
            editor("導覽", .tour, ""),
            .separator(),
            item(Text.terms, #selector(AppDelegate.showTerms(_:))),
            item(Text.notices, #selector(AppDelegate.showNotices(_:))),
            .separator(),
            item("在 Finder 顯示授權檔案", #selector(AppDelegate.revealLicences(_:))),
        ])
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
