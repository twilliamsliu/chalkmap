using System.Diagnostics;
using System.Text;

namespace Chalkmap;

/// <summary>The editor's local server as a child of this program: started with it, stopped with it (shell/mac/EditorServer.swift).
///
/// The server prints one line, "chalkmap-editor ready PORT TOKEN", when it listens, and stops when its standard input
/// closes: so it also stops when this program ends in any way, with nothing left running behind. The token is the
/// server's secret for this run (editor/host.py): it comes over the pipe and nowhere else.</summary>
sealed class EditorServer
{
    public sealed record Ready(int Port, string Token);

    public const string ReadyPrefix = "chalkmap-editor ready ";        // editor/host.py READY
    const string TokenCharacters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";   // secrets.token_urlsafe
    public static readonly TimeSpan Startup = TimeSpan.FromSeconds(60);      // a first start may wait on a virus scan of the whole Python
    const int ErrorLinesKept = 12;                                      // the end of what the server said went wrong, for the message

    readonly Process process = new();
    readonly Queue<string> errors = new();
    bool answered;
    bool stopping;

    /// <summary>The port and token in a ready line, or null for any other line.</summary>
    public static Ready? ReadyIn(string line)
    {
        line = line.Trim();                                             // as the Python side strips it (host.heard)
        if (!line.StartsWith(ReadyPrefix, StringComparison.Ordinal)) return null;
        var words = line[ReadyPrefix.Length..].Split(' ');
        if (words.Length != 2 || !int.TryParse(words[0], out var port) || port is < 1 or > 65535) return null;
        var token = words[1];
        if (token.Length is < 32 or > 128 || !token.All(TokenCharacters.Contains)) return null;
        return new Ready(port, token);
    }

    /// <summary>Starts the server. <paramref name="ready"/> is called once, on the UI thread, with the port and token or
    /// with why it failed; <paramref name="lost"/> on the UI thread if the server ends by itself after it was ready.</summary>
    public void Start(Launch launch, SynchronizationContext ui, Action<Ready?, string?> ready, Action lost)
    {
        var start = new ProcessStartInfo(launch.Python)
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            StandardOutputEncoding = Encoding.UTF8,
            RedirectStandardError = true,                               // a program of this kind has none: what goes wrong before logging starts is kept
            StandardErrorEncoding = Encoding.UTF8,
        };
        foreach (var option in launch.PythonOptions) start.ArgumentList.Add(option);
        start.ArgumentList.Add(launch.Server);
        start.ArgumentList.Add("--hosted");
        start.Environment.Clear();
        foreach (var (name, value) in launch.Environment) start.Environment[name] = value;
        process.StartInfo = start;
        process.EnableRaisingEvents = true;

        void Answer(Ready? told, string? why) => ui.Post(_ =>
        {
            if (answered) return;
            answered = true;
            ready(told, why);
        }, null);

        process.OutputDataReceived += (_, line) =>
        {
            if (line.Data is { } text && ReadyIn(text) is { } told) Answer(told, null);
        };
        process.ErrorDataReceived += (_, line) =>
        {
            if (line.Data is not { } text) return;
            lock (errors)
            {
                errors.Enqueue(text);
                while (errors.Count > ErrorLinesKept) errors.Dequeue();
            }
        };
        process.Exited += (_, _) =>
        {
            try { process.WaitForExit(); } catch (InvalidOperationException) { }   // what it last wrote is read before it is reported
            ui.Post(_ =>
            {
                if (stopping) return;
                if (answered) lost(); else Answer(null, Text.Exited(SafeExitCode()) + Said());
            }, null);
        };
        try
        {
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
        }
        catch (Exception error)
        {
            Answer(null, Text.NotStarted(error.Message));
            return;
        }
        _ = Task.Delay(Startup).ContinueWith(_ => ui.Post(_ =>
        {
            if (answered) return;
            Stop();                                                     // a server that never answered must not linger, or report later
            Answer(null, Text.NoAnswer);
        }, null));
    }

    string Said()
    {
        lock (errors) return errors.Count == 0 ? "" : "\n\n" + string.Join("\n", errors);
    }

    int SafeExitCode()
    {
        try { return process.ExitCode; } catch (InvalidOperationException) { return -1; }
    }

    public void Stop()
    {
        stopping = true;
        try { process.StandardInput.Close(); } catch (InvalidOperationException) { }    // the server takes this as "the shell is gone"
        try
        {
            if (!process.HasExited && !process.WaitForExit(2000)) process.Kill(entireProcessTree: true);
        }
        catch (InvalidOperationException) { }                          // never started
    }
}
