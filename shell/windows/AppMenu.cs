namespace Chalkmap;

/// <summary>What the menus can ask of the editor page (shell/mac/AppMenu.swift): the command's name on the page
/// (<c>chalkmapEditor.run</c> in editor/static/app.js), and the page's word for what must be allowed.</summary>
sealed record EditorCommand(string Name, string Needs)
{
    public static readonly EditorCommand New = new("new", "fresh"), Open = new("open", "open"),
        Save = new("save", "save"), SaveAs = new("saveAs", "save"),
        ExportPng = new("exportPng", "export"), ExportPdf = new("exportPdf", "export"),
        CopyPicture = new("copyPicture", "export"), Print = new("print", "export"),
        Undo = new("undo", "undo"), Redo = new("redo", "redo"), Refresh = new("refresh", "refresh"),
        ZoomIn = new("zoomIn", "view"), ZoomOut = new("zoomOut", "view"), ZoomFit = new("zoomFit", "view"),
        Settings = new("settings", "settings"), TogglePanel = new("togglePanel", "panel"),
        Focus = new("focus", "focus"), Tour = new("tour", "tour"), Packs = new("packs", "packs");
}

/// <summary>The menu bar: everything the page's buttons do, with the keys a Windows user reaches for. The keys are
/// shown here but taken by the page (WINDOWS_KEYS in editor/static/app.js), which hears them first.</summary>
static class AppMenu
{
    public sealed record Actions(
        Action<EditorCommand> Run, Action AddData, Action<string> OpenRecent, Action ClearRecent,
        Action ShowHelp, Action ShowTerms, Action ShowNotices, Action RevealLicences, Action ShowAbout,
        Action Quit, Action FullScreen, Action<string> Edit);

    /// <summary>Builds the menus. <paramref name="allowed"/> says whether a command may run now; items follow it each
    /// time their menu opens, as the macOS shell validates its items.</summary>
    public static MenuStrip Build(Actions act, Func<EditorCommand, bool> allowed, Func<IReadOnlyList<string>> recentFiles,
                                  Func<bool> hasNotices)
    {
        ToolStripMenuItem Command(string title, EditorCommand command, string keys = "")
        {
            var item = new ToolStripMenuItem(title) { ShortcutKeyDisplayString = keys, Tag = command };
            item.Click += (_, _) => act.Run(command);
            return item;
        }
        ToolStripMenuItem Item(string title, Action action, string keys = "")
        {
            var item = new ToolStripMenuItem(title) { ShortcutKeyDisplayString = keys };
            item.Click += (_, _) => action();
            return item;
        }

        var recent = new ToolStripMenuItem("打開最近使用過的檔案");
        recent.DropDownOpening += (_, _) =>
        {
            recent.DropDownItems.Clear();
            foreach (var file in recentFiles())
            {
                var entry = Item(Path.GetFileNameWithoutExtension(file), () => act.OpenRecent(file));
                entry.ToolTipText = file;
                recent.DropDownItems.Add(entry);
            }
            if (recentFiles().Count > 0) recent.DropDownItems.Add(new ToolStripSeparator());
            var clear = Item("清除選單", act.ClearRecent);
            clear.Enabled = recentFiles().Count > 0;
            recent.DropDownItems.Add(clear);
        };
        recent.DropDownItems.Add(new ToolStripMenuItem("（沒有）") { Enabled = false });   // so the arrow shows before it is first opened

        var addData = Item("安裝圖資⋯", act.AddData);
        var file = Menu("檔案(&F)",
            Command("新增", EditorCommand.New, "Ctrl+N"), Command("打開⋯", EditorCommand.Open, "Ctrl+O"), recent,
            new ToolStripSeparator(), addData, Command("圖資管理⋯", EditorCommand.Packs),
            new ToolStripSeparator(), Command("儲存", EditorCommand.Save, "Ctrl+S"), Command("另存新檔⋯", EditorCommand.SaveAs, "Ctrl+Shift+S"),
            new ToolStripSeparator(), Command("匯出 PNG⋯", EditorCommand.ExportPng, "Ctrl+E"), Command("匯出 PDF⋯", EditorCommand.ExportPdf, "Ctrl+Shift+E"),
            Command("複製圖片", EditorCommand.CopyPicture, "Ctrl+Shift+C"),
            new ToolStripSeparator(), Command("列印⋯", EditorCommand.Print, "Ctrl+P"),
            new ToolStripSeparator(), Command("設定⋯", EditorCommand.Settings, "Ctrl+,"),
            new ToolStripSeparator(), Item("結束", act.Quit, "Alt+F4"));
        var edit = Menu("編輯(&E)",
            Command("還原", EditorCommand.Undo, "Ctrl+Z"), Command("重做", EditorCommand.Redo, "Ctrl+Y"),
            new ToolStripSeparator(),
            Item("剪下", () => act.Edit("cut"), "Ctrl+X"), Item("複製", () => act.Edit("copy"), "Ctrl+C"),
            Item("貼上", () => act.Edit("paste"), "Ctrl+V"), Item("全選", () => act.Edit("selectAll"), "Ctrl+A"));
        var view = Menu("顯示方式(&V)",
            Command("放大", EditorCommand.ZoomIn, "Ctrl++"), Command("縮小", EditorCommand.ZoomOut, "Ctrl+-"),
            Command("完整範圍", EditorCommand.ZoomFit, "Ctrl+0"),
            new ToolStripSeparator(), Command("更新預覽", EditorCommand.Refresh, "F5"),
            new ToolStripSeparator(), Command("顯示或隱藏設定面板", EditorCommand.TogglePanel, "Ctrl+\\"),
            Command("專注模式", EditorCommand.Focus, "Ctrl+Shift+F"),
            new ToolStripSeparator(), Item("全螢幕", act.FullScreen, "F11"));
        var notices = Item(Text.Notices, act.ShowNotices);
        var licences = Item("打開授權檔案所在的資料夾", act.RevealLicences);
        var help = Menu("說明(&H)",
            Item(Text.Help, act.ShowHelp, "F1"), Command("導覽", EditorCommand.Tour),
            new ToolStripSeparator(), Item(Text.Terms, act.ShowTerms), notices, licences,
            new ToolStripSeparator(), Item($"關於「{Text.AppName}」", act.ShowAbout));

        // An item is available exactly when the page's own button for it is.
        foreach (var menu in new[] { file, edit, view, help })
        {
            menu.DropDownOpening += (_, _) =>
            {
                foreach (var entry in menu.DropDownItems.OfType<ToolStripMenuItem>())
                    if (entry.Tag is EditorCommand command) entry.Enabled = allowed(command);
                addData.Enabled = allowed(EditorCommand.Packs);
                recent.Enabled = allowed(EditorCommand.Open);
                notices.Enabled = licences.Enabled = hasNotices();
            };
        }
        var bar = new MenuStrip();
        bar.Items.AddRange([file, edit, view, help]);
        return bar;
    }

    static ToolStripMenuItem Menu(string title, params ToolStripItem[] items)
    {
        var menu = new ToolStripMenuItem(title);
        menu.DropDownItems.AddRange(items);
        return menu;
    }
}
