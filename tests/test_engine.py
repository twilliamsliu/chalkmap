"""Running the engine: being called off, and saying which step a drawing is at."""
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from geomaps import catalog, engine


def watched(test: unittest.TestCase) -> engine.Watch:
    watch = engine.Watch()
    token = engine.WATCH.set(watch)
    test.addCleanup(engine.WATCH.reset, token)
    return watch


class StageTest(unittest.TestCase):
    def test_without_a_watch_nothing_happens(self):
        engine.stage("繪圖中")

    def test_the_watch_shows_the_step(self):
        watch = watched(self)
        engine.stage("繪圖中")
        self.assertEqual(watch.stage, "繪圖中")

    def test_a_cancelled_drawing_stops_at_its_next_step(self):
        watched(self).cancel()
        with self.assertRaises(engine.Cancelled):
            engine.stage("繪圖中")


WINDOWS = sys.platform.startswith("win")
STANDIN_SOURCE = Path(__file__).with_name("standin") / "engine.cs"


def windows_csc() -> Path:
    """The C# compiler that comes with Windows (.NET Framework 4), for the stand-in engine."""
    windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
    for framework in ("Framework64", "Framework"):
        csc = windir / "Microsoft.NET" / framework / "v4.0.30319" / "csc.exe"
        if csc.exists():
            return csc
    raise unittest.SkipTest("needs the C# compiler of Windows' .NET Framework 4 for the stand-in engine")


class RunTest(unittest.TestCase):
    """A stand-in plays the engine: a shell script that ends in exec, or on Windows tests/standin/engine.cs.
    Either way one process, as the engine is, so that what kills the engine kills it."""

    @classmethod
    def setUpClass(cls) -> None:
        if not WINDOWS:
            return
        cls.built = tempfile.TemporaryDirectory(prefix="chalkmap-standin-")
        cls.standin = Path(cls.built.name) / "engine.exe"
        done = subprocess.run([str(windows_csc()), "/nologo", "/optimize", f"/out:{cls.standin}", str(STANDIN_SOURCE)],
                              capture_output=True, text=True)
        if done.returncode != 0:
            cls.built.cleanup()
            raise RuntimeError(f"the stand-in engine did not compile:\n{done.stdout}{done.stderr}")

    @classmethod
    def tearDownClass(cls) -> None:
        if WINDOWS:
            cls.built.cleanup()

    def engine_that(self, *steps: tuple) -> None:
        """Stands in for the engine, doing these steps in order: ("stderr", line), ("exit", code), ("sleep", seconds)."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        if WINDOWS:
            cli = Path(folder.name) / "engine.exe"
            shutil.copyfile(self.standin, cli)
            (Path(folder.name) / "standin.txt").write_text("".join(f"{what} {value}\n" for what, value in steps),
                                                         encoding="utf-8")
        else:
            said = {"stderr": "echo '{}' >&2", "exit": "exit {}", "sleep": "exec sleep {}"}   # exec: one process
            cli = Path(folder.name) / "engine"
            cli.write_text("#!/bin/sh\n" + "".join(said[what].format(value) + "\n" for what, value in steps),
                           encoding="utf-8")
            cli.chmod(cli.stat().st_mode | stat.S_IXUSR)
        patcher = mock.patch.object(catalog, "CLI", cli)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_notes_come_back_when_it_ends(self):
        self.engine_that(("stderr", "rustgis-cli: something odd"))
        self.assertEqual(engine.run([], []), ["something odd"])

    def test_a_failure_is_reported(self):
        self.engine_that(("stderr", "rustgis-cli: no such layer"), ("exit", 3))
        with self.assertRaisesRegex(engine.EngineError, "no such layer"):
            engine.run([], [])

    def test_stop_all_ends_every_engine_still_running(self):
        # The server is going: an engine left running would draw on, for nobody, after the program has quit.
        self.engine_that(("sleep", 30))
        failed = []
        def draw():
            try:
                engine.run([], [])
            except engine.EngineError as error:
                failed.append(error)
        thread = threading.Thread(target=draw)
        began = time.monotonic()
        thread.start()
        while not engine.running() and time.monotonic() - began < 5:
            time.sleep(0.02)
        self.assertEqual(engine.running(), 1)
        engine.stop_all()
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertLess(time.monotonic() - began, 5)
        self.assertEqual((len(failed), engine.running()), (1, 0))

    def test_called_off_while_running_it_is_stopped(self):
        self.engine_that(("sleep", 30))
        watch = watched(self)
        threading.Timer(0.3, watch.cancel).start()
        began = time.monotonic()
        with self.assertRaises(engine.Cancelled):
            engine.run([], [])
        self.assertLess(time.monotonic() - began, 5)

    def test_one_that_never_ends_is_stopped(self):
        self.engine_that(("sleep", 30))
        with mock.patch.object(engine, "TIMEOUT_SECONDS", 0.3), self.assertRaisesRegex(engine.EngineError, "已中止"):
            engine.run([], [])


if __name__ == "__main__":
    unittest.main()


class EnvironmentTest(unittest.TestCase):
    """Where the engine is told to find the program's fonts, and to keep its own files, on each system."""

    def test_on_macos_home_is_the_font_folder(self):
        from geomaps import catalog, engine
        env = engine.environment("darwin", {"HOME": "/Users/someone", "LOCALAPPDATA": "unused"})
        self.assertEqual(env["HOME"], str(catalog.FONT_HOME))
        self.assertEqual(env["LOCALAPPDATA"], "unused")
        self.assertNotIn("RUSTGIS_CACHE_DIR", env)

    def test_on_windows_localappdata_is_the_font_folder_and_the_engine_writes_to_the_cache(self):
        from geomaps import catalog, engine
        env = engine.environment("win32", {"LOCALAPPDATA": r"C:\Users\someone\AppData\Local"})
        self.assertEqual(env["LOCALAPPDATA"], str(catalog.FONT_HOME))
        self.assertEqual(env["RUSTGIS_APP_DATA_DIR"], str(catalog.CACHE / "engine"))
        self.assertEqual(env["RUSTGIS_CACHE_DIR"], env["RUSTGIS_APP_DATA_DIR"])


class PopenOptionsTest(unittest.TestCase):
    def test_the_engine_never_reads_the_servers_input(self):
        # Under a shell the server's stdin is a pipe that stays open: an engine reading it would wait for ever.
        for platform in ("darwin", "win32"):
            self.assertIs(engine.popen_options(platform)["stdin"], subprocess.DEVNULL)

    def test_no_console_window_on_windows_only(self):
        self.assertEqual(engine.popen_options("win32")["creationflags"], 0x08000000)
        self.assertNotIn("creationflags", engine.popen_options("darwin"))


class PartsTest(unittest.TestCase):
    """Commands too many for one command line (Windows takes 32,767 characters) go in several runs."""

    def pairs(self, count, size=100):
        return [a for i in range(count) for a in ("--cmd", f"layer.x={{\"n\": \"{'x' * size}{i}\"}}")]

    def test_a_short_map_is_one_run(self):
        commands = self.pairs(10)
        self.assertEqual(engine.parts(["--data", "a.geojson"], commands, engine.MAX_COMMAND_LINE), [commands])

    def test_a_long_map_is_split_into_runs_each_within_the_limit_and_in_order(self):
        commands = self.pairs(400)
        runs = engine.parts(["--data", "a.geojson"], commands, limit=5_000)
        self.assertGreater(len(runs), 1)
        self.assertEqual([c for run in runs for c in run], commands)          # nothing lost, nothing out of order
        for run in runs:
            self.assertEqual(run[0::2], ["--cmd"] * (len(run) // 2))           # never a pair cut in two
            self.assertLessEqual(sum(len(a) + 3 for a in run), 5_000)

    def test_each_run_fits_the_command_line_as_windows_writes_it(self):
        # Quotes and spaces make Windows' command line longer than the arguments' own lengths.
        dense = [a for i in range(300) for a in ("--cmd", 'layout.text={"text": "臺北 \\"市\\" ' + 'x' * 60 + f' {i}", "font": "Noto Sans TC"}}')]
        data = ["--data", "C:\\Users\\老師 的 資料\\area.geojson"]
        for run in engine.parts(data, dense, 8_000):
            self.assertLessEqual(len(subprocess.list2cmdline(["C:\\x\\rustgis-cli.exe", "run", *data, *run])) + 600, 8_000 + 600)

    def test_no_commands_is_one_empty_run(self):
        self.assertEqual(engine.parts([], [], engine.MAX_COMMAND_LINE), [[]])

    @unittest.skipUnless(catalog.CLI.exists(), "needs the engine")
    def test_a_map_drawn_in_parts_is_the_same_picture(self):
        from geomaps import templates, translate
        cat = catalog.load()
        template = next(t for t in templates.offered(cat, []) if t["id"] == "grey")
        with tempfile.TemporaryDirectory() as folder:
            pictures = []
            for name, limit in (("whole", engine.MAX_COMMAND_LINE), ("parts", 3_000)):
                out = Path(folder) / f"{name}.png"
                job = translate.build(template["recipe"], cat, out, 40)
                with mock.patch.object(engine, "_run_once", wraps=engine._run_once) as runs:
                    engine.run(job.data, job.commands, limit)
                self.assertEqual(runs.call_count > 1, name == "parts")
                pictures.append(out.read_bytes())
            self.assertEqual(pictures[0], pictures[1])
