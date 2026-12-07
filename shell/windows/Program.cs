// Chalkmap 地理出圖 for Windows: a window of its own around the editor page.
//
// It starts the editor's local server (editor/server.py --hosted) with Python, shows the page it serves in WebView2,
// and supplies what a browser would: a menu bar, and dialogs for choosing where to save. Drawing the maps is all on
// the server's side. As shell/mac does for the Mac.
//
//     dotnet run --project shell/windows -- --server editor\server.py --python python
using System.IO.Pipes;
using System.Text;

namespace Chalkmap;

static class Program
{
    /// <summary>One copy for each user: a second launch hands its files (a map double-clicked, data dropped on the
    /// program) to the first, over a pipe only this user can reach, and ends.</summary>
    static string Name => $"Chalkmap-{Environment.UserName}-{System.Diagnostics.Process.GetCurrentProcess().SessionId}";   // per sign-in, as Local\ is

    static readonly TimeSpan ListenAgain = TimeSpan.FromSeconds(1);

    [STAThread]
    static int Main(string[] arguments)
    {
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        Application.ThreadException += (_, e) => Crashed(e.Exception, ending: false);
        AppDomain.CurrentDomain.UnhandledException += (_, e) => Crashed(e.ExceptionObject as Exception, ending: true);
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Launch launch;
        try
        {
            launch = Launch.Resolve(arguments, AppContext.BaseDirectory, Environment.GetEnvironmentVariables()
                .Cast<System.Collections.DictionaryEntry>().ToDictionary(e => (string)e.Key, e => (string?)e.Value ?? ""));
        }
        catch (LaunchError error)
        {
            MessageBox.Show(error.Message, Text.CannotStart, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        if (!launch.Testing) _ = Task.Run(TidyTemporary);
        var files = FilesIn(arguments);
        using var single = launch.Testing ? null : new Mutex(true, $@"Local\{Name}", out var first) is var m && first ? m : HandOff(m, files);
        if (single is null && !launch.Testing) return 0;
        var editor = new EditorForm(launch, new RecentFiles(Path.Combine(Launch.Own, "recent.json")));
        if (!launch.Testing) editor.Shown += (_, _) => Listen(editor);       // once the window can be handed to
        if (files.Count > 0) editor.Shown += (_, _) => editor.HandOver(files);
        Application.Run(editor);
        return 0;
    }

    public static string CrashLog => Path.Combine(Launch.Own, "crash.log");
    static int crashing;

    /// <summary>Something no part of the program expected: written down where the user can find it, and said.</summary>
    static void Crashed(Exception? error, bool ending)
    {
        var report = $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} Chalkmap {Application.ProductVersion.Split('+')[0]}\n{error}\n\n";
        try
        {
            Directory.CreateDirectory(Launch.Own);
            File.AppendAllText(CrashLog, report, new UTF8Encoding(false));
        }
        catch (Exception) { }                                           // nowhere to write: the message still says what happened
        if (Interlocked.Exchange(ref crashing, 1) == 1) return;          // said once: an error that repeats does not stack messages
        MessageBox.Show(Text.Crashed(error?.Message ?? "?", CrashLog), Text.AppName, MessageBoxButtons.OK, MessageBoxIcon.Error);
        if (!ending) Application.Exit();                                // the window takes ApplicationExitCall without asking
    }

    static readonly TimeSpan TemporaryKept = TimeSpan.FromDays(1);

    /// <summary>What a save or an export cut short left in the temporary folder (chalkmap-…), a day old or more: in the
    /// background, at launch. Anything in use is left.</summary>
    static void TidyTemporary()
    {
        try
        {
            foreach (var left in new DirectoryInfo(Path.GetTempPath()).EnumerateFileSystemInfos("chalkmap-*"))
            {
                if (DateTime.UtcNow - left.LastWriteTimeUtc < TemporaryKept) continue;
                try
                {
                    if (left is DirectoryInfo folder) folder.Delete(true); else left.Delete();
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException) { }
            }
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.Security.SecurityException) { }
    }

    /// <summary>The files named on the command line (a map double-clicked, files dropped on the program), not its options.</summary>
    static List<string> FilesIn(string[] arguments)
    {
        var options = new HashSet<string> { "--server", "--python", "--page-test", "--check" };
        var files = new List<string>();
        for (var at = 0; at < arguments.Length; at++)
        {
            if (options.Contains(arguments[at])) { at++; continue; }
            if (File.Exists(arguments[at]) || Directory.Exists(arguments[at])) files.Add(Path.GetFullPath(arguments[at]));
        }
        return files;
    }

    const int AnyProcess = -1;                                          // ASFW_ANY

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool AllowSetForegroundWindow(int processId);

    /// <summary>Another copy is running: gives it the files and brings it forward. Null, for this copy to end.</summary>
    static Mutex? HandOff(Mutex mine, List<string> files)
    {
        mine.Dispose();
        try
        {
            using var pipe = new NamedPipeClientStream(".", Name, PipeDirection.Out, PipeOptions.CurrentUserOnly);
            _ = AllowSetForegroundWindow(AnyProcess);                   // the copy running may come forward: this one has the right to
            pipe.Connect(3000);
            using var writer = new StreamWriter(pipe, new UTF8Encoding(false));
            writer.WriteLine(files.Count == 0 ? "" : string.Join("\n", files));
        }
        catch (Exception error) when (error is IOException or TimeoutException) { }
        return null;
    }

    /// <summary>Hears a second launch: the files it was given come to this window, which comes forward.</summary>
    static void Listen(EditorForm editor)
    {
        var thread = new Thread(() =>
        {
            while (true)
            {
                try
                {
                    using var pipe = new NamedPipeServerStream(Name, PipeDirection.In, 1, PipeTransmissionMode.Byte, PipeOptions.CurrentUserOnly);
                    pipe.WaitForConnection();
                    using var reader = new StreamReader(pipe, Encoding.UTF8);
                    var files = reader.ReadToEnd().Split('\n', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries).ToList();
                    editor.BeginInvoke(() => editor.HandOver(files));
                }
                catch (Exception error) when (error is IOException or ObjectDisposedException or InvalidOperationException or UnauthorizedAccessException)
                {
                    Thread.Sleep(ListenAgain);                               // not a busy loop if the pipe cannot be made
                }
            }
        }) { IsBackground = true, Name = "second launch" };
        thread.Start();
    }
}
