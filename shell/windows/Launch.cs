namespace Chalkmap;

/// <summary>What to run to get the editor's server, and how this copy was started (shell/mac/Launch.swift).
///
/// Installed, the program sits beside a <c>resources</c> folder laid out as the macOS application's Resources:
/// <c>python\python.exe</c>, <c>engine\rustgis-cli.exe</c>, <c>app\editor\server.py</c>, the data and the fonts
/// (packaging/build_windows.py). In development the caller says where the server and Python are.</summary>
sealed record Launch(string Python, string Server, string[] PythonOptions, Dictionary<string, string> Environment, bool Installed)
{
    public const string ResourcesVariable = "CHALKMAP_RESOURCES";      // read by geomaps/paths.py
    public const string StateVariable = "CHALKMAP_STATE";
    public const string SupportFolder = "Chalkmap";                     // geomaps/paths.py APP_FOLDER, under %LOCALAPPDATA%

    public string? PageTest { get; init; }                              // --page-test SCRIPT.js: run a page test and quit
    public string? Snapshot { get; init; }                              // --check OUT.png: check a build and quit
    public bool Testing => PageTest is not null || Snapshot is not null;

    /// <summary>The user's own folder: data added, the terms agreed to, the cache and the log (geomaps/paths.py).</summary>
    public static string Own => Path.Combine(System.Environment.GetFolderPath(System.Environment.SpecialFolder.LocalApplicationData), SupportFolder);

    public string Help => Path.Combine(Path.GetDirectoryName(Server)!, "help.md");
    public string Terms => Path.Combine(Path.GetDirectoryName(Server)!, "terms.md");
    public string? Notices => Installed ? Path.Combine(Resources!, "licenses", "NOTICE.md") : null;
    public string? Resources => Environment.GetValueOrDefault(ResourcesVariable);
    public static string Log => Path.Combine(Own, "editor.log");

    /// <summary>Installed when a resources folder sits beside the program; else development, from the arguments.</summary>
    public static Launch Resolve(string[] arguments, string programFolder, IDictionary<string, string> environment)
    {
        // Windows names variables in any case; one written twice in different cases (Path, PATH) keeps the last, never a crash.
        var settings = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        foreach (var (name, value) in environment) settings[name] = value;
        string? Value(string flag) => Array.IndexOf(arguments, flag) is var at and >= 0 && at + 1 < arguments.Length ? arguments[at + 1] : null;
        var pageTest = Value("--page-test");
        var snapshot = Value("--check");
        var resources = Path.Combine(programFolder, "resources");
        if (File.Exists(Path.Combine(resources, "app", "editor", "server.py")))
        {
            var python = Path.Combine(resources, "python", "python.exe");
            if (!File.Exists(python)) throw new LaunchError($"找不到必要的檔案：{python}");
            settings[ResourcesVariable] = resources;
            if (snapshot is not null) settings[StateVariable] = Path.Combine(Path.GetTempPath(), $"chalkmap-check-{Guid.NewGuid()}");
            return new Launch(python, Path.Combine(resources, "app", "editor", "server.py"), [.. Isolated, .. CompiledElsewhere()], settings, true)
                { PageTest = pageTest, Snapshot = snapshot };
        }
        var server = Value("--server") ?? throw new LaunchError(
            "usage: Chalkmap --server PATH\\TO\\editor\\server.py [--python PATH] [--page-test SCRIPT.js] [--check SNAPSHOT.png]");
        var developmentPython = Value("--python") ?? "python";
        if (!File.Exists(server)) throw new LaunchError($"找不到必要的檔案：{server}");
        return new Launch(developmentPython, server, Isolated, settings, false) { PageTest = pageTest, Snapshot = snapshot };
    }

    // No user site-packages, no PYTHON* variables; and UTF-8 for its pipes and files whatever the system's code page (-X is not a variable).
    static readonly string[] Isolated = ["-I", "-X", "utf8"];

    /// <summary>Python's compiled copies of its modules go to the user's cache, not beside them inside the program's
    /// folder, which may be read-only (as shell/mac does).</summary>
    static string[] CompiledElsewhere() => ["-X", "pycache_prefix=" + Path.Combine(Own, "cache", "pycache")];
}

sealed class LaunchError(string message) : Exception(message);
