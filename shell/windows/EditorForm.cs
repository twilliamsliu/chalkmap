using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace Chalkmap;

/// <summary>What the page last said about itself (<c>tellHost</c> in editor/static/shell.js).</summary>
sealed class PageState
{
    public Dictionary<string, bool> Can = [];
    public string? DocumentName;
    public bool Edited;
    public bool Started;
    public bool Ready;                                                  // the page has spoken once: its commands exist
}

/// <summary>The one window: the editor page, and the native dialogs for what a browser would do with its own
/// (choosing where a download goes, asking before changes are thrown away). As shell/mac/EditorWindow.swift and
/// main.swift between them, with WebView2 for WKWebView.</summary>
sealed class EditorForm : Form
{
    public const string RecipeExtension = "chalkmap";
    static readonly string[] RecipeExtensions = [RecipeExtension, "geomap", "json"];   // .geomap: recipe files saved until 0.18.0
    // And folders (geomaps/intake.py). A .csv is the list of addresses some data sets' pages offer: added, it is told for what it is.
    static readonly string[] DataExtensions = ["zip", "tif", "tiff", "csv"];
    const long LargestRecipeBytes = 200_000;                           // the server takes a request of at most 256 KB
    static readonly TimeSpan LeavingAnswer = TimeSpan.FromSeconds(1);  // how long the page has to say whether it has changes
    static readonly TimeSpan SaveStart = TimeSpan.FromSeconds(3);      // how long a save asked for on closing has to reach its dialog
    static readonly TimeSpan ReadyAnyway = TimeSpan.FromSeconds(4);    // take the splash away even if the page has not spoken
    static readonly Size PrintWindowSmallest = new(1100, 760);         // room for Edge's print preview beside its settings
    const int ReloadsAllowed = 3;                                      // within ReloadsCounted of each other
    static readonly TimeSpan ReloadsCounted = TimeSpan.FromMinutes(10);

    enum Leaving { Close, Replace }
    sealed record Saving(string Temporary, string Destination, bool IsRecipe, Leaving? Then);

    readonly Launch launch;
    readonly RecentFiles recent;
    readonly EditorServer server = new();
    readonly WebView2 web = new() { Dock = DockStyle.Fill };
    readonly Splash splash;
    readonly Image? programIcon = Splash.ProgramIcon();
    readonly MenuStrip menu;
    readonly SynchronizationContext ui;
    readonly PageState state = new();
    readonly bool muted;                                                // --page-test: hears the page, tells it nothing, does nothing
    readonly List<string> unheard = [];                                // --page-test: what the page said before the script was there to hear
    readonly Dictionary<int, TaskCompletionSource<JsonElement>> answers = [];
    readonly HashSet<Saving> savings = [];                             // downloads under way, each finished once
    readonly Dictionary<int, string> offers = [];                      // files handed to the page to open, by the number given with each
    readonly List<string> waitingToOpen = [];
    readonly List<string> waitingData = [];
    CoreWebView2Environment? environment;
    Uri? home;
    int lastOffer, lastAnswer, reloads;
    DateTime lastReload;
    string? documentFile;                                              // where the recipe on screen was opened from or saved to
    string? chosen;                                                     // the file picked in the page's own Open
    bool saveElsewhere = true;                                          // the next recipe save asks where, even if the file is known
    string? lastExport;
    Leaving? afterSaving;                                              // the next recipe save is the one chosen in the question
    bool asking, mayClose, serverGone, dialogUp;
    FormWindowState beforeFullScreen;

    public EditorForm(Launch launch, RecentFiles recent)
    {
        this.launch = launch;
        this.recent = recent;
        muted = launch.PageTest is not null;
        ui = SynchronizationContext.Current ?? new WindowsFormsSynchronizationContext();
        Text = Chalkmap.Text.ProductName;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Size = new Size(1360, 860);
        MinimumSize = new Size(1100, 680);
        StartPosition = FormStartPosition.CenterScreen;
        splash = new Splash(Chalkmap.Text.AppName, Chalkmap.Text.Tagline, programIcon, Dark(RememberedTheme()));
        splash.Say(Chalkmap.Text.StartingEngine);
        menu = AppMenu.Build(new AppMenu.Actions(Run, ChooseData, file => Open(file), recent.Clear, () => ShowText(launch.Help, Chalkmap.Text.Help),
                                                 () => ShowText(launch.Terms, Chalkmap.Text.Terms), () => { if (launch.Notices is { } n) ShowText(n, Chalkmap.Text.Notices); },
                                                 RevealLicences, ShowAbout, Close, ToggleFullScreen, EditKey),
                             Allows, () => recent.Files, () => launch.Notices is { } n && File.Exists(n));
        MainMenuStrip = menu;
        Controls.Add(web);
        Controls.Add(splash);
        Controls.Add(menu);
        splash.BringToFront();
        recent.Changed += TellRecent;
        Shown += async (_, _) => await StartAsync();
    }

    // MARK: Starting

    async Task StartAsync()
    {
        try
        {
            var data = launch.Testing ? Path.Combine(Path.GetTempPath(), $"chalkmap-webview-{Guid.NewGuid()}") : Path.Combine(Launch.Own, "webview");
            environment = await CoreWebView2Environment.CreateAsync(null, data);
            await web.EnsureCoreWebView2Async(environment);
        }
        catch (WebView2RuntimeNotFoundException)
        {
            GiveUp(Chalkmap.Text.CannotStart, Chalkmap.Text.NoWebView);
            return;
        }
        catch (Exception error)                                         // its folder unwritable, or held by another copy
        {
            GiveUp(Chalkmap.Text.CannotStart, $"{error.Message} (0x{error.HResult:X8})");
            return;
        }
        var core = web.CoreWebView2;
        core.Settings.AreDevToolsEnabled = !launch.Installed;
        core.Settings.IsStatusBarEnabled = false;
        core.Settings.AreBrowserAcceleratorKeysEnabled = !launch.Installed;    // no Ctrl+P, F5, Ctrl+F of a browser in the program
        core.Settings.IsZoomControlEnabled = false;                    // Ctrl and the wheel zoom the map (the page), not the page's size
        core.Settings.IsPinchZoomEnabled = false;
        core.Settings.IsSwipeNavigationEnabled = false;
        core.Settings.IsGeneralAutofillEnabled = false;
        core.Settings.IsPasswordAutosaveEnabled = false;
        core.WebMessageReceived += Heard;
        core.DownloadStarting += DownloadStarting;
        core.NavigationStarting += NavigationStarting;
        core.NewWindowRequested += (_, e) => { e.Handled = true; OpenOutside(e.Uri); };
        core.ProcessFailed += ProcessFailed;
        core.ContextMenuRequested += (_, e) =>
        {
            // Only what makes sense in a program: no Reload, no Inspect, no Save As of the page.
            foreach (var item in e.MenuItems.Where(i => i.Name is not ("cut" or "copy" or "paste" or "selectAll")).ToList()) e.MenuItems.Remove(item);
        };
        splash.Say(Chalkmap.Text.StartingEngine);
        server.Start(launch, ui, ServerAnswered, ServerLost);
    }

    void ServerAnswered(EditorServer.Ready? told, string? why)
    {
        if (told is null)
        {
            var hint = launch.Installed ? "\n\n" + Chalkmap.Text.LogHint(Launch.Log) : "";
            GiveUp(Chalkmap.Text.CannotStart, why + hint);
            return;
        }
        splash.Say(Chalkmap.Text.PreparingWindow);
        // The token is the server's for this run: the page reads it from its address and sends it with every request (editor/static/api.js).
        var fragment = launch.Snapshot is not null && launch.PageTest is null ? "#taiwan" : "";
        home = new Uri($"http://127.0.0.1:{told.Port}/?token={told.Token}{fragment}");
        web.CoreWebView2.Navigate(home.AbsoluteUri);
        _ = Task.Delay(ReadyAnyway).ContinueWith(_ => ui.Post(_ => Reveal(), null));
        if (launch.PageTest is { } script) _ = PageTestAsync(script);
        else if (launch.Snapshot is { } picture) _ = CheckAsync(picture);
    }

    void Reveal()
    {
        if (!splash.Visible) return;
        if (splash.Remaining > TimeSpan.Zero)                           // up its shortest time first, as on the Mac
        {
            _ = Task.Delay(splash.Remaining).ContinueWith(_ => ui.Post(_ => Reveal(), null));
            return;
        }
        splash.Visible = false;
        web.Focus();
    }

    /// <summary>Files from outside: the command line, a second launch, a drop on the window. Maps are opened, data added.</summary>
    public void HandOver(IEnumerable<string> files)
    {
        var list = files.ToList();
        foreach (var file in list.Where(f => !IsData(f))) Open(file);
        var data = list.Where(IsData).ToList();
        if (data.Count > 0) AddData(data);
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
    }

    static bool IsData(string file)
    {
        var kind = Path.GetExtension(file).TrimStart('.').ToLowerInvariant();
        if (RecipeExtensions.Contains(kind)) return false;
        return DataExtensions.Contains(kind) || Directory.Exists(file);
    }

    // MARK: Talking with the page

    static string Json(object? value) => JsonSerializer.Serialize(value);

    /// <summary>Calls one of the functions the page offers a shell (<c>window.chalkmapEditor</c> in editor/static/app.js).</summary>
    void Ask(string function, params object?[] arguments)
    {
        if (muted || web.CoreWebView2 is null) return;
        _ = web.CoreWebView2.ExecuteScriptAsync($"if (window.chalkmapEditor) window.chalkmapEditor[{Json(function)}](...{Json(arguments)})");
    }

    void Run(EditorCommand command) => Ask("run", command.Name);

    bool Allows(EditorCommand command) => !dialogUp && state.Can.GetValueOrDefault(command.Needs);

    /// <summary>Runs <paramref name="body"/> in the page as the body of an async function whose arguments are
    /// <paramref name="arguments"/>' names, and gives what it returns. ExecuteScriptAsync does not wait for a promise:
    /// the answer comes back as a message.</summary>
    Task<JsonElement> CallPage(string body, Dictionary<string, object?>? arguments = null)
    {
        arguments ??= [];
        var id = ++lastAnswer;
        var waiting = new TaskCompletionSource<JsonElement>();
        answers[id] = waiting;
        var names = string.Join(", ", arguments.Keys);
        var script = $$"""
            (async () => {
              const post = (answer) => window.chrome.webview.postMessage(JSON.stringify({ kind: "__answer", id: {{id}}, ...answer }));
              try { post({ ok: true, value: (await (async ({ {{names}} }) => { {{body}} })({{Json(arguments)}})) ?? null }); }
              catch (error) { post({ ok: false, error: String(error?.stack ?? error) }); }
            })();
            """;
        _ = web.CoreWebView2.ExecuteScriptAsync(script);
        return waiting.Task;
    }

    bool FromEditor(string? address) =>
        home is not null && Uri.TryCreate(address, UriKind.Absolute, out var from)
        && from.Scheme == home.Scheme && from.Host == home.Host && from.Port == home.Port;

    /// <summary>News from the page. Anything not from the editor's own address, or not shaped as news, is ignored.</summary>
    void Heard(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (!FromEditor(e.Source)) return;
        string text;
        try { text = e.TryGetWebMessageAsString(); } catch (ArgumentException) { return; }
        JsonElement news;
        try
        {
            using var parsed = JsonDocument.Parse(text);
            news = parsed.RootElement.Clone();
        }
        catch (JsonException) { return; }
        if (news.ValueKind != JsonValueKind.Object) return;
        var kind = Str(news, "kind");
        if (kind == "__answer")
        {
            if (Int(news, "id") is { } id && answers.Remove(id, out var waiting))
            {
                if (Bool(news, "ok") == true) waiting.SetResult(news.TryGetProperty("value", out var value) ? value.Clone() : default);
                else waiting.SetException(new Exception(Str(news, "error") ?? "no answer"));
            }
            return;
        }
        var files = e.AdditionalObjects?.OfType<CoreWebView2File>().Select(f => f.Path).ToList() ?? [];
        if (muted)                                                      // a test script hears the page and answers it; the shell does nothing
        {
            unheard.Add(text);
            _ = web.CoreWebView2.ExecuteScriptAsync($"window.pageTestHeard?.(JSON.parse({Json(text)}))");
            return;
        }
        if (!Follow(kind, news, files)) return;                         // news of a kind this shell does not know
        if (!state.Ready) FirstWord();
    }

    static string? Str(JsonElement news, string name) => news.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
    static bool? Bool(JsonElement news, string name) => news.TryGetProperty(name, out var v) && v.ValueKind is JsonValueKind.True or JsonValueKind.False ? v.GetBoolean() : null;
    static int? Int(JsonElement news, string name) => news.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var n) ? n : null;

    /// <summary>Does what the page's news calls for. False for news of a kind this shell does not know.</summary>
    bool Follow(string? kind, JsonElement news, List<string> files)
    {
        switch (kind)
        {
            case "actions":
                if (news.TryGetProperty("can", out var can) && can.ValueKind == JsonValueKind.Object)
                    state.Can = can.EnumerateObject().ToDictionary(p => p.Name, p => p.Value.ValueKind == JsonValueKind.True);
                break;
            case "document":
                state.DocumentName = Str(news, "name");
                state.Edited = Bool(news, "edited") ?? false;
                state.Started = Bool(news, "started") ?? false;
                ShowDocument();
                break;
            case "opened": FileOpened(news); break;
            case "chosen": chosen = files.FirstOrDefault(); break;         // the page's Open: where the file it is opening came from
            case "dropped": HandOver(files); break;
            case "choosing": break;                                    // the page's own file chooser is WebView2's, with the page's filter
            case "theme": WearTheme(Str(news, "theme")); break;
            case "saving": saveElsewhere = Bool(news, "elsewhere") ?? true; break;
            case "print": PrintSheet(news); break;
            case "copy": CopyPicture(news); break;
            case "reveal": if (lastExport is not null) Reveal(lastExport); break;
            case "chooseData": ChooseData(); break;
            case "quit": mayClose = true; Close(); break;               // the terms were not agreed to: the program closes
            case "openRecent":
                if (Int(news, "index") is { } index && index >= 0 && index < recent.Files.Count) Open(recent.Files[index]);
                break;
            case "unsaved": UnsavedSaid(); break;
            case "help": ShowText(launch.Help, Chalkmap.Text.Help); break;
            case "fullScreen": ToggleFullScreen(); break;              // F11 in the page (WebView2 keeps the key from the form)
            default: return false;
        }
        return true;
    }

    void FirstWord()
    {
        state.Ready = true;
        Reveal();
        TellRecent();
        foreach (var file in waitingToOpen) Open(file);
        waitingToOpen.Clear();
        if (waitingData.Count > 0) AddData([.. waitingData]);
        waitingData.Clear();
    }

    void TellRecent() => Ask("recent", recent.Files.Select(Path.GetFileName).ToArray(), recent.Keys.ToArray());

    /// <summary>A file is now the map on screen: by the number this shell gave with it, or the one just picked in the
    /// page's Open. Left unknown, Save asks where to write; a guess could write this map over another file.</summary>
    void FileOpened(JsonElement news)
    {
        var name = Str(news, "name");
        var file = Int(news, "offer") is { } offer ? offers.GetValueOrDefault(offer) : chosen;
        documentFile = file is not null && string.Equals(Path.GetFileName(file), name, StringComparison.OrdinalIgnoreCase) ? file : null;
        offers.Clear();
        chosen = null;
        if (documentFile is not null)
        {
            recent.Note(documentFile);
            Ask("pictured", RecentFiles.KeyOf(Path.GetFullPath(documentFile)));
        }
        ShowDocument();
    }

    /// <summary>The title bar says which file this is and, by a star, whether it has changes.</summary>
    void ShowDocument()
    {
        if (state.DocumentName is null) documentFile = null;           // a new map: it has no file yet
        var name = state.DocumentName ?? (state.Started ? Chalkmap.Text.Untitled : null);
        Text = name is null ? Chalkmap.Text.ProductName : $"{(state.Edited ? "*" : "")}{name} - {Chalkmap.Text.AppName}";
    }

    // MARK: Opening and adding

    public void Open(string file)
    {
        if (!state.Ready) { waitingToOpen.Add(file); return; }
        try
        {
            if (new FileInfo(file).Length > LargestRecipeBytes) { Warn(Chalkmap.Text.CannotOpen, Chalkmap.Text.TooLarge); return; }
            string text;
            try { text = new UTF8Encoding(false, true).GetString(File.ReadAllBytes(file)); }
            catch (DecoderFallbackException) { Warn(Chalkmap.Text.CannotOpen, Chalkmap.Text.NotText); return; }
            offers[++lastOffer] = file;
            Ask("openRecipe", Path.GetFileName(file), text, lastOffer);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            if (!File.Exists(file)) { recent.Forget(file); Warn(Chalkmap.Text.CannotOpen, Chalkmap.Text.FileGone); return; }
            Warn(Chalkmap.Text.CannotOpen, error.Message);
        }
    }

    void AddData(IReadOnlyList<string> files)
    {
        if (!state.Ready) { waitingData.AddRange(files); return; }
        Ask("addData", (object)files.ToArray());                      // one argument, the list: a string[] alone would be spread into params
    }

    /// <summary>The dialog for choosing data to add: zips and .tifs, several at once. A folder is dragged onto the window.</summary>
    void ChooseData()
    {
        using var dialog = new OpenFileDialog
        {
            Title = Chalkmap.Text.ChooseData, Multiselect = true,
            Filter = $"{Chalkmap.Text.DataFiles}|*.zip;*.tif;*.tiff|{Chalkmap.Text.AllFiles}|*.*",
        };
        if (WithDialog(() => dialog.ShowDialog(this)) == DialogResult.OK) AddData(dialog.FileNames);
    }

    // MARK: Saving what the page hands over (a recipe, a PNG, a PDF)

    /// <summary>The download is written to a temporary file and moved over the chosen one when complete, so a file the
    /// user chose to replace is never left half-written.</summary>
    void DownloadStarting(object? sender, CoreWebView2DownloadStartingEventArgs e)
    {
        if (muted) { e.Cancel = true; return; }                         // a test saves nothing
        var deferral = e.GetDeferral();
        var suggested = Path.GetFileName(e.ResultFilePath);
        BeginInvoke(() =>
        {
            try { Decide(e, suggested); }
            finally { deferral.Complete(); }
        });
    }

    void Decide(CoreWebView2DownloadStartingEventArgs e, string suggested)
    {
        var extension = Path.GetExtension(suggested).TrimStart('.').ToLowerInvariant();
        var isRecipe = extension == RecipeExtension;
        var then = isRecipe ? afterSaving : null;
        var elsewhere = saveElsewhere;
        if (isRecipe) { afterSaving = null; saveElsewhere = true; }    // these belong to this one save from here on
        string? destination = null;
        // Save, for a map that has a file: written over that file without asking where.
        if (isRecipe && !elsewhere && documentFile is not null && string.Equals(Path.GetFileName(documentFile), suggested, StringComparison.OrdinalIgnoreCase)
            && Path.GetExtension(documentFile).Equals("." + RecipeExtension, StringComparison.OrdinalIgnoreCase))
            destination = documentFile;
        else
        {
            using var dialog = new SaveFileDialog
            {
                FileName = suggested, AddExtension = true, DefaultExt = extension, OverwritePrompt = true,
                Filter = $"{(isRecipe ? Chalkmap.Text.RecipeFiles : extension.ToUpperInvariant())}|*.{extension}",
            };
            if (WithDialog(() => dialog.ShowDialog(this)) == DialogResult.OK) destination = dialog.FileName;
        }
        if (destination is null)
        {
            e.Cancel = true;
            Ask("say", Chalkmap.Text.NotSaved);
            NotSaved(then);
            return;
        }
        var folder = Path.Combine(Path.GetTempPath(), $"chalkmap-{Guid.NewGuid()}");
        try { Directory.CreateDirectory(folder); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            e.Cancel = true;
            Failed(error.Message);
            NotSaved(then);
            return;
        }
        var temporary = Path.Combine(folder, Path.GetFileName(destination));
        e.ResultFilePath = temporary;
        e.Handled = true;                                               // no browser download bubble
        // Each download keeps its own saving: the operation WebView2 hands to StateChanged need not be the same .NET
        // object as this one, so looking it up by object would find nothing and leave the file in the temporary folder.
        var saving = new Saving(temporary, destination, isRecipe, then);
        var operation = e.DownloadOperation;
        savings.Add(saving);
        operation.StateChanged += (_, _) => ui.Post(_ => Finished(operation, saving), null);
    }

    void Finished(CoreWebView2DownloadOperation operation, Saving saving)
    {
        if (operation.State == CoreWebView2DownloadState.InProgress || !savings.Remove(saving)) return;
        var folder = Path.GetDirectoryName(saving.Temporary)!;
        try
        {
            if (operation.State != CoreWebView2DownloadState.Completed)
            {
                NotSaved(saving.Then);
                Failed(operation.InterruptReason.ToString());
                return;
            }
            try { PutInPlace(saving.Temporary, saving.Destination); }
            catch (Exception error) when (error is IOException or UnauthorizedAccessException)
            {
                Failed(error.Message);
                NotSaved(saving.Then);
                return;
            }
            var name = Path.GetFileName(saving.Destination);
            if (!saving.IsRecipe)
            {
                lastExport = saving.Destination;
                Ask("exported", name);
                return;
            }
            documentFile = saving.Destination;
            recent.Note(saving.Destination);
            Ask("saved", name);                                         // the page now counts its changes as kept
            Ask("pictured", RecentFiles.KeyOf(Path.GetFullPath(saving.Destination)));
            if (saving.Then == Leaving.Close) CloseNow();
            else if (saving.Then == Leaving.Replace) Ask("proceed");
        }
        finally
        {
            try { Directory.Delete(folder, true); } catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
        }
    }

    /// <summary>The finished file over the chosen one. It is first copied beside it, so that the last step is a rename
    /// on one drive (a USB stick, D:, a network folder as much as C:): the chosen file is whole before and whole after.</summary>
    static void PutInPlace(string temporary, string destination)
    {
        var beside = Path.Combine(Path.GetDirectoryName(destination)!, $".{Path.GetFileName(destination)}.{Guid.NewGuid():N}.tmp");
        try
        {
            File.Copy(temporary, beside);
            File.Move(beside, destination, overwrite: true);
        }
        finally
        {
            try { File.Delete(beside); } catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
        }
    }

    void Failed(string why)
    {
        Ask("say", Chalkmap.Text.CannotSave);
        Warn(Chalkmap.Text.CannotSave, why);
    }

    // MARK: Printing and copying

    /// <summary>Prints the PDF the page hands over (<c>printMap</c> in editor/static/files.js): shown in a window of its
    /// own with the print dialog over it: Edge's, which shows a preview, as the Mac's does.</summary>
    void PrintSheet(JsonElement news)
    {
        byte[] pdf;
        try { pdf = Convert.FromBase64String(Str(news, "pdf") ?? ""); }
        catch (FormatException) { pdf = []; }
        if (pdf.Length == 0 || environment is null)
        {
            Ask("say", Chalkmap.Text.NotPrinted);
            Warn(Chalkmap.Text.CannotPrint, Chalkmap.Text.PrintUnreadable);
            return;
        }
        var file = Path.Combine(Path.GetTempPath(), $"chalkmap-print-{Guid.NewGuid()}.pdf");
        try { File.WriteAllBytes(file, pdf); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Ask("say", Chalkmap.Text.NotPrinted);
            Warn(Chalkmap.Text.CannotPrint, error.Message);
            return;
        }
        var title = Str(news, "title") ?? Chalkmap.Text.AppName;
        // As large as the editor's window: Edge's print dialog shows its preview beside the settings only when there is room.
        var window = new Form { Text = $"{Chalkmap.Text.PrintTitle}：{title}", Size = Size, MinimumSize = PrintWindowSmallest, StartPosition = FormStartPosition.CenterParent, Icon = Icon };
        var viewer = new WebView2 { Dock = DockStyle.Fill };
        window.Controls.Add(viewer);
        window.FormClosed += (_, _) => { try { File.Delete(file); } catch (Exception error) when (error is IOException or UnauthorizedAccessException) { } };
        window.Shown += async (_, _) =>
        {
            try { await viewer.EnsureCoreWebView2Async(environment); }
            catch (Exception error)
            {
                window.Close();
                Warn(Chalkmap.Text.CannotPrint, error.Message);
                return;
            }
            void Loaded(object? sender, CoreWebView2NavigationCompletedEventArgs e)
            {
                viewer.CoreWebView2.NavigationCompleted -= Loaded;     // once: the print dialog for this sheet only
                if (e.IsSuccess) viewer.CoreWebView2.ShowPrintUI(CoreWebView2PrintDialogKind.Browser);   // with a preview; the system's own shows none for a PDF
                else Warn(Chalkmap.Text.CannotPrint, Chalkmap.Text.PrintUnreadable);
            }
            viewer.CoreWebView2.NavigationCompleted += Loaded;
            viewer.CoreWebView2.Navigate(new Uri(file).AbsoluteUri);
        };
        window.Show(this);
    }

    /// <summary>The map as a picture on the clipboard, to paste into slides or a document: as PNG, and as a bitmap for
    /// programs that take only that.</summary>
    void CopyPicture(JsonElement news)
    {
        try
        {
            var png = Convert.FromBase64String(Str(news, "png") ?? "");
            using var stream = new MemoryStream(png);
            using var image = Image.FromStream(stream);
            var data = new DataObject();
            data.SetData("PNG", false, new MemoryStream(png));
            data.SetImage(new Bitmap(image));
            Clipboard.SetDataObject(data, true);
            Ask("say", Chalkmap.Text.Copied);
        }
        catch (Exception error) when (error is FormatException or ArgumentException or ExternalException)
        {
            Ask("say", Chalkmap.Text.NotCopied);
        }
    }

    // MARK: Navigation

    /// <summary>The window shows the editor and nothing else: any other address goes to the user's browser.</summary>
    void NavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (home is null || !Uri.TryCreate(e.Uri, UriKind.Absolute, out var to)) { e.Cancel = true; return; }
        if (FromEditor(e.Uri)) return;
        if (to.Scheme == "blob" && FromEditor(e.Uri["blob:".Length..])) return;    // a file the page hands over to be saved
        e.Cancel = true;
        OpenOutside(e.Uri);
    }

    static void OpenOutside(string address)
    {
        if (Uri.TryCreate(address, UriKind.Absolute, out var to) && to.Scheme is "http" or "https")
            StartQuietly(new ProcessStartInfo(to.AbsoluteUri) { UseShellExecute = true });
    }

    /// <summary>The file selected in a File Explorer window.</summary>
    static void Reveal(string file) => StartQuietly(new ProcessStartInfo("explorer.exe", $"/select,\"{file}\""));

    /// <summary>Starts another program for the user; if there is none to start (no browser set), nothing happens.</summary>
    static void StartQuietly(ProcessStartInfo start)
    {
        try { Process.Start(start)?.Dispose(); }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException) { }
    }

    /// <summary>The page's own process ended: it is loaded again (what was not saved is gone with it), but not for ever if
    /// it keeps ending. A page only slow to answer is left to recover. If WebView2 itself ended, the window cannot go on.</summary>
    void ProcessFailed(object? sender, CoreWebView2ProcessFailedEventArgs e)
    {
        if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
        {
            GiveUp(Chalkmap.Text.CannotShow, Chalkmap.Text.Reopen);
            return;
        }
        if (e.ProcessFailedKind != CoreWebView2ProcessFailedKind.RenderProcessExited) return;
        if (DateTime.UtcNow - lastReload > ReloadsCounted) reloads = 0;
        lastReload = DateTime.UtcNow;
        if (++reloads > ReloadsAllowed) { GiveUp(Chalkmap.Text.CannotShow, Chalkmap.Text.Reopen); return; }
        state.Ready = false;
        if (home is not null) web.CoreWebView2?.Navigate(home.AbsoluteUri);
    }

    // MARK: Closing

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        var forced = e.CloseReason is CloseReason.WindowsShutDown or CloseReason.TaskManagerClosing;
        if (!mayClose && !forced && !launch.Testing && state.Ready)
        {
            e.Cancel = true;
            RequestClose();
            return;
        }
        base.OnFormClosing(e);
    }

    protected override void OnFormClosed(FormClosedEventArgs e)
    {
        server.Stop();
        base.OnFormClosed(e);
    }

    /// <summary>Closes the window, after asking what to do with changes not yet saved. The page is asked afresh, so
    /// that words still being typed in a box count; if it does not answer, what it last reported stands.</summary>
    void RequestClose()
    {
        if (asking || dialogUp) return;
        asking = true;
        _ = CloseOrAskAsync();
    }

    async Task CloseOrAskAsync()
    {
        var edited = state.Edited;
        try
        {
            var answer = CallPage("return window.chalkmapEditor ? window.chalkmapEditor.leaving() : false");
            if (await Task.WhenAny(answer, Task.Delay(LeavingAnswer)) == answer && answer.IsCompletedSuccessfully)
                edited = answer.Result.ValueKind == JsonValueKind.True;
        }
        catch (Exception error) when (error is InvalidOperationException or COMException) { }    // the page is gone: what it last said stands
        if (edited) AskAboutChanges(Leaving.Close); else CloseNow();
    }

    /// <summary>The server ended after the editor was up: the window closes, whatever is on screen, but changes not yet
    /// saved are still asked about, with no way to stay.</summary>
    void ServerLost()
    {
        if (!state.Ready) { GiveUp(Chalkmap.Text.StoppedUnexpectedly, Chalkmap.Text.Reopen); return; }
        WithDialog(() => MessageBox.Show(this, Chalkmap.Text.ReopenAfterSaving, Chalkmap.Text.StoppedUnexpectedly, MessageBoxButtons.OK, MessageBoxIcon.Error));
        serverGone = true;
        if (asking || mayClose) return;
        asking = true;
        _ = CloseOrAskAsync();
    }

    void UnsavedSaid()
    {
        if (asking || dialogUp) { Ask("stay"); return; }
        asking = true;
        AskAboutChanges(Leaving.Replace);
    }

    /// <summary>Save, cancel, or go on without saving. A save goes through the page and its dialog, and the leaving follows it.</summary>
    void AskAboutChanges(Leaving leaving)
    {
        var save = new TaskDialogButton(Chalkmap.Text.Save);
        var dontSave = new TaskDialogButton(Chalkmap.Text.DontSave);
        var page = new TaskDialogPage
        {
            Caption = Chalkmap.Text.AppName, Heading = Chalkmap.Text.Unsaved(state.DocumentName), Text = Chalkmap.Text.UnsavedDetail,
            Icon = Icon is { } own ? new TaskDialogIcon(own) : TaskDialogIcon.Warning,      // the program's own, as on the Mac
            AllowCancel = !serverGone,
        };
        page.Buttons.Add(save);
        page.Buttons.Add(dontSave);
        if (!serverGone) page.Buttons.Add(TaskDialogButton.Cancel);
        Activate();
        var answer = WithDialog(() => TaskDialog.ShowDialog(this, page));
        asking = false;
        if (answer == save)
        {
            if (!Allows(EditorCommand.Save))
            {
                NotSaved(leaving);
                Ask("say", Chalkmap.Text.BusyNotSaved);
                return;
            }
            afterSaving = leaving;
            Run(EditorCommand.Save);
            // If the save never reaches its dialog, a later, ordinary save must not close the window or replace the map.
            _ = Task.Delay(SaveStart).ContinueWith(_ => ui.Post(_ =>
            {
                if (afterSaving is not { } then) return;
                afterSaving = null;
                NotSaved(then);
            }, null));
        }
        else if (answer == dontSave)
        {
            if (leaving == Leaving.Close) CloseNow(); else Ask("proceed");
        }
        else if (leaving == Leaving.Replace) Ask("stay");
    }

    /// <summary>A save chosen in the closing question did not happen. The page keeps its map and the window stays,
    /// except once the server is gone: then the question comes again, so that the program still ends.</summary>
    void NotSaved(Leaving? then)
    {
        if (then == Leaving.Replace) Ask("stay");
        if (then != Leaving.Close || !serverGone || asking) return;
        asking = true;
        BeginInvoke(() => AskAboutChanges(Leaving.Close));
    }

    void CloseNow()
    {
        asking = false;
        mayClose = true;
        Close();
    }

    // MARK: The rest of the menus

    void EditKey(string what)
    {
        web.Focus();
        BeginInvoke(() => SendKeys.Send(what switch { "cut" => "^x", "copy" => "^c", "paste" => "^v", _ => "^a" }));    // once the focus has moved
    }

    /// <summary>F11 in and out of full screen, which hides the menu: the only way out once there. Heard here when the
    /// menu has the focus; when the page has it, the page tells (bindWindowsKeys in editor/static/app.js).</summary>
    protected override bool ProcessCmdKey(ref Message message, Keys keys)
    {
        if (keys != Keys.F11) return base.ProcessCmdKey(ref message, keys);
        ToggleFullScreen();
        return true;
    }

    void ToggleFullScreen()
    {
        if (FormBorderStyle == FormBorderStyle.None)
        {
            FormBorderStyle = FormBorderStyle.Sizable;
            WindowState = beforeFullScreen;
            menu.Visible = true;
        }
        else
        {
            beforeFullScreen = WindowState;
            menu.Visible = false;
            FormBorderStyle = FormBorderStyle.None;
            WindowState = FormWindowState.Normal;                      // a maximised window keeps the taskbar: go through normal to cover it
            WindowState = FormWindowState.Maximized;
            Ask("say", Chalkmap.Text.LeaveFullScreen);
        }
    }

    void RevealLicences()
    {
        if (launch.Notices is { } file && File.Exists(file)) Reveal(file);
    }

    void ShowAbout() => WithDialog(() => MessageBox.Show(this, $"{Chalkmap.Text.ProductName}\n{Chalkmap.Text.Tagline}\n\nVersion {Application.ProductVersion.Split('+')[0]}",
                                                    $"關於「{Chalkmap.Text.AppName}」", MessageBoxButtons.OK, MessageBoxIcon.Information));

    void ShowText(string file, string title)
    {
        try { new TextForm(title, File.ReadAllText(file, Encoding.UTF8), Icon).Show(this); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { Warn(Chalkmap.Text.CannotShowText, file); }
    }

    /// <summary>Dresses the title bar as the page is: "light", "dark", or anything else to follow the system.</summary>
    void WearTheme(string? theme)
    {
        RememberTheme(theme);
        var dark = Dark(theme);
        var value = dark ? 1 : 0;
        _ = DwmSetWindowAttribute(Handle, 20, ref value, sizeof(int));  // DWMWA_USE_IMMERSIVE_DARK_MODE (Windows 10 2004 and later)
    }

    static bool Dark(string? theme) => theme switch { "dark" => true, "light" => false, _ => SystemUsesDarkMode() };

    /// <summary>The page's theme is kept for the next launch, so that the splash is light or dark as the editor will be.</summary>
    static string ThemeFile => Path.Combine(Launch.Own, "theme.txt");

    static string? RememberedTheme()
    {
        try { return File.ReadAllText(ThemeFile).Trim(); }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { return null; }
    }

    static void RememberTheme(string? theme)
    {
        if (theme is null || theme == RememberedTheme()) return;
        try
        {
            Directory.CreateDirectory(Launch.Own);
            File.WriteAllText(ThemeFile, theme);
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
    }

    static bool SystemUsesDarkMode()
    {
        using var key = Microsoft.Win32.Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize");
        return key?.GetValue("AppsUseLightTheme") is int light && light == 0;
    }

    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);

    T WithDialog<T>(Func<T> show)
    {
        dialogUp = true;
        try { return show(); } finally { dialogUp = false; }
    }

    void Warn(string title, string detail) => WithDialog(() => MessageBox.Show(this, detail, title, MessageBoxButtons.OK, MessageBoxIcon.Warning));

    void GiveUp(string title, string detail)
    {
        WithDialog(() => MessageBox.Show(this, detail, title, MessageBoxButtons.OK, MessageBoxIcon.Error));
        mayClose = true;
        Close();
    }

    // MARK: Tests (`--page-test SCRIPT.js`, `--check OUT.png`)

    static readonly Lazy<StreamWriter> Output = new(() => new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true });

    static void Say(string line)
    {
        lock (Output) Output.Value.WriteLine(line);
    }

    void Quit(int code)
    {
        server.Stop();
        Environment.Exit(code);
    }

    async Task WhenPageIsUpAsync()
    {
        while ((await web.CoreWebView2.ExecuteScriptAsync("Boolean(window.chalkmapEditor)")) != "true") await Task.Delay(200);
    }

    /// <summary>Runs a test script in the page once the page has started (tests/page/run.py), prints what it returns after
    /// "page-test: ", and quits: with 0 when the script ran to its end, whatever it found.</summary>
    async Task PageTestAsync(string file)
    {
        string script;
        try { script = await File.ReadAllTextAsync(file, Encoding.UTF8); }
        catch (IOException) { Say($"page-test: cannot read {file}"); Quit(2); return; }
        _ = Task.Delay(TimeSpan.FromSeconds(420)).ContinueWith(_ => { Say("page-test: timed out"); Quit(3); });
        await WhenPageIsUpAsync();
        try
        {
            var result = await CallPage(script, new() { ["backlog"] = unheard.ToArray() });
            Say($"page-test: {(result.ValueKind == JsonValueKind.String ? result.GetString() : result.GetRawText())}");
            Quit(0);
        }
        catch (Exception error)
        {
            Say($"page-test: script failed: {error.Message}");
            Quit(2);
        }
    }

    /// <summary>Checks a build: lets the page draw past the terms, prints what it reported and which menu commands are
    /// available, saves a picture of the window, and quits.</summary>
    async Task CheckAsync(string picture)
    {
        await WhenPageIsUpAsync();
        await Task.Delay(2000);
        await web.CoreWebView2.ExecuteScriptAsync("document.getElementById('terms-accept')?.click()");
        await Task.Delay(1000);
        await web.CoreWebView2.ExecuteScriptAsync("document.getElementById('tour-later')?.click()");
        await Task.Delay(4000);
        Say($"title: {Text} ready: {state.Ready} can: {string.Join(" ", state.Can.Select(p => $"{p.Key}={(p.Value ? "on" : "off")}"))}");
        await using (var stream = File.Create(picture)) await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png, stream);
        Quit(0);
    }
}
