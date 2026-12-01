using System.Text;
using System.Text.Json;

namespace Chalkmap;

/// <summary>The recipe files opened or saved lately, newest first, kept between launches in the user's own folder
/// (shell/mac/Recent.swift).</summary>
sealed class RecentFiles(string store)
{
    public const int Limit = 8;
    public event Action? Changed;

    public IReadOnlyList<string> Files => Read();

    /// <summary>A short name for where each file is, the same from one launch to the next: the page keeps a small picture of each map under it.</summary>
    public IReadOnlyList<string> Keys => Files.Select(KeyOf).ToList();

    /// <summary>FNV-1a over the path's UTF-8 bytes, in lowercase hexadecimal, as the macOS shell computes it.</summary>
    public static string KeyOf(string path)
    {
        var hash = 0xcbf29ce484222325UL;
        foreach (var b in Encoding.UTF8.GetBytes(path)) hash = (hash ^ b) * 0x100000001b3UL;
        return hash.ToString("x");
    }

    /// <summary><paramref name="list"/> with <paramref name="path"/> moved or added to the front, and no longer than the limit.</summary>
    public static List<string> Adding(string path, IEnumerable<string> list) =>
        new[] { path }.Concat(list.Where(p => !string.Equals(p, path, StringComparison.OrdinalIgnoreCase))).Take(Limit).ToList();

    public void Note(string file) => Keep(Adding(Path.GetFullPath(file), Read()));

    public void Forget(string file) => Keep(Read().Where(p => !string.Equals(p, Path.GetFullPath(file), StringComparison.OrdinalIgnoreCase)).ToList());

    public void Clear() => Keep([]);

    List<string> Read()
    {
        try { return JsonSerializer.Deserialize<List<string>>(File.ReadAllText(store)) ?? []; }
        catch (Exception error) when (error is IOException or JsonException or UnauthorizedAccessException) { return []; }
    }

    void Keep(List<string> next)
    {
        if (next.SequenceEqual(Read())) return;
        try
        {
            Directory.CreateDirectory(Path.GetDirectoryName(store)!);
            var draft = store + ".tmp";
            File.WriteAllText(draft, JsonSerializer.Serialize(next));
            File.Move(draft, store, overwrite: true);                     // all of it or none
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException) { return; }
        Changed?.Invoke();
    }
}
