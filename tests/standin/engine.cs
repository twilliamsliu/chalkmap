// A stand-in for the engine on Windows, for tests/test_engine.py RunTest: one native process, as rustgis-cli.exe is,
// so that killing it ends it (a .cmd script's child would outlive cmd.exe). Elsewhere the tests stand a shell script in.
//
// It does what standin.txt beside it says, a step to a line: "stderr TEXT" writes a line to standard error,
// "sleep SECONDS" waits, "exit CODE" is what it ends with. The arguments the engine is given are ignored.
//
// Compiled by the tests with the C# compiler that comes with Windows (.NET Framework 4), so C# 5 only.
using System;
using System.Globalization;
using System.IO;
using System.Threading;

static class StandIn
{
    static int Main(string[] args)
    {
        int code = 0;
        string steps = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "standin.txt");
        foreach (string line in File.ReadAllLines(steps))
        {
            int space = line.IndexOf(' ');
            string what = space < 0 ? line : line.Substring(0, space);
            string rest = space < 0 ? "" : line.Substring(space + 1);
            if (what == "stderr")
            {
                Console.Error.WriteLine(rest);
                Console.Error.Flush();
            }
            else if (what == "sleep")
                Thread.Sleep((int)(double.Parse(rest, CultureInfo.InvariantCulture) * 1000));
            else if (what == "exit")
                code = int.Parse(rest, CultureInfo.InvariantCulture);
        }
        return code;
    }
}
