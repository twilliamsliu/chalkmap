#!/usr/bin/env python3
"""Builds the Windows program: one folder with Chalkmap.exe beside its resources, and its zip.

    python3 packaging/build_windows.py [--arch x64|arm64] [--out DIST] [--no-zip]

Runs on macOS, Windows or Linux with the .NET SDK (10 or later) on the PATH. The program the user opens is the shell
in `shell/windows/` (C#, WebView2), published here self-contained, so the computer needs no .NET of its own. Beside it,
`resources/` is laid out as the macOS application's Resources (packaging/build_mac.py), with the same data and fonts:

    Chalkmap\\Chalkmap.exe, the .NET runtime and WebView2's loader
    Chalkmap\\resources\\app           this checkout's editor/, geomaps/ and VERSION
    Chalkmap\\resources\\python        CPython for Windows (python-build-standalone), checked against packaging/pins.json
    Chalkmap\\resources\\engine        rustgis-cli.exe and what sits beside it in RustGIS's portable zip, checked likewise
    Chalkmap\\resources\\fonts\\Microsoft\\Windows\\Fonts    where the engine looks on Windows (geomaps/engine.py)
    Chalkmap\\resources\\data, licenses

Python and the engine for Windows come from the archives kept in the workspace's tools/windows (as downloaded from
their releases, named in pins.json); the build stops unless each is the one pinned. The templates' small pictures are
drawn here with the engine for the system the build runs on (the workspace's), then that engine is taken out again.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

import build_mac as mac
from build_mac import PINS, REPO, WORKSPACE, WORK, copy, mismatch, sha256_of

ARCHIVE_NAME = "chalkmap-{version}-windows-{arch}.zip"
TOOLS = WORKSPACE / "tools/windows"
SHELL = REPO / "shell/windows/Chalkmap.csproj"
RUNTIME_IDS = {"x64": "win-x64", "arm64": "win-arm64"}
ENGINE_ARCH = {"x64": "x86_64", "arm64": "aarch64"}
PUBLISH_SECONDS = 900
# Parts of the Windows runtime the editor never uses: Tk and its tests, the pip and venv tooling, headers.
PYTHON_UNUSED = ["include", "libs", "tcl", "Scripts", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/ensurepip",
                 "Lib/venv", "Lib/test", "DLLs/_tkinter.pyd", "DLLs/tcl86t.dll", "DLLs/tk86t.dll"]
HOST_ENGINE = "rustgis-cli.exe" if sys.platform.startswith("win") else "rustgis-cli"
# The libraries in the Windows runtime (its DLLs and modules), whose licences are among packaging/licenses/python.
PYTHON_LIBRARIES = "bzip2、Expat、libffi、liblzma（XZ Utils）、mpdecimal、OpenSSL 3、SQLite、zlib"


def extract_tar(archive: Path, into: Path) -> None:
    """Unpacks a tar archive, refusing a member that would land outside `into` (an absolute path, "..", a link out).
    Python 3.12 and later do this themselves (filter="data"); older ones are checked here first."""
    with tarfile.open(archive) as tar:
        try:
            tar.extractall(into, filter="data")
            return
        except TypeError:                                   # no filter before Python 3.12
            pass
        root = Path(into).resolve()
        for member in tar.getmembers():
            target = (root / member.name).resolve()
            linked = (target.parent / member.linkname).resolve() if member.issym() or member.islnk() else target
            if root not in (target, *target.parents) or root not in (linked, *linked.parents) or member.isdev():
                raise SystemExit(f"{archive.name}: {member.name} would land outside {into}")
        tar.extractall(into)


def pinned(name: str, arch: str) -> dict:
    """What pins.json records of the Windows Python or engine for this architecture."""
    try:
        return PINS["windows"][name][arch]
    except KeyError:
        sys.exit(f"packaging/pins.json has no windows.{name}.{arch}: record the release's file and SHA-256 first")


def checked_archive(name: str, arch: str) -> Path:
    """The release archive kept in tools/windows, stopping the build unless it is the one pinned."""
    pins = pinned(name, arch)
    archive = TOOLS / pins["file"]
    if not archive.is_file():
        sys.exit(f"missing: {archive}\n  download {pins['url']}\n  (SHA-256 {pins['sha256']})")
    found = sha256_of(archive)
    if found != pins["sha256"]:
        mismatch(f"the Windows {name}", archive, pins["sha256"], found)
    return archive


def add_python(arch: str, target: Path) -> str:
    """Unpacks the pinned runtime without the parts the editor never uses. Returns its version."""
    archive = checked_archive("python", arch)
    with tempfile.TemporaryDirectory(prefix="chalkmap-python-") as folder:
        extract_tar(archive, Path(folder))
        copy(Path(folder) / "python", target)
    for pattern in PYTHON_UNUSED:
        for path in sorted(target.glob(pattern)):
            shutil.rmtree(path) if path.is_dir() else path.unlink()
    found = sha256_of(target / "python.exe")
    wanted = pinned("python", arch).get("binary")
    if wanted and found != wanted:
        mismatch("the Windows python.exe", target / "python.exe", wanted, found)
    return PINS["python"]["version"].rsplit(".", 1)[0]


ENGINE_FILES = ("rustgis-cli.exe",)                   # not RustGIS's desktop program (rustgis.exe), which sits beside it
ENGINE_LICENCES = ("LICENSE", "THIRD-PARTY-LICENSES.txt")


def add_engine(arch: str, target: Path, licences: Path) -> None:
    """The command-line engine from RustGIS's portable zip, and its licences."""
    archive = checked_archive("engine", arch)
    with zipfile.ZipFile(archive) as zipped:
        for member in zipped.namelist():
            name = Path(member).name
            if name in ENGINE_FILES or name in ENGINE_LICENCES:
                place = (target if name in ENGINE_FILES else licences) / name
                place.parent.mkdir(parents=True, exist_ok=True)
                place.write_bytes(zipped.read(member))
    if not (target / "rustgis-cli.exe").is_file():
        sys.exit(f"{archive.name} has no rustgis-cli.exe")
    wanted = pinned("engine", arch).get("binary")
    if wanted and sha256_of(target / "rustgis-cli.exe") != wanted:
        mismatch("rustgis-cli.exe", target / "rustgis-cli.exe", wanted, sha256_of(target / "rustgis-cli.exe"))


def windows_fonts(resources: Path) -> None:
    """Moves the fonts from where the engine looks on macOS (as build_mac.add_fonts puts them) to where it looks on Windows."""
    mac_folder, windows_folder = resources / "fonts/Library/Fonts", resources / "fonts/Microsoft/Windows/Fonts"
    windows_folder.parent.mkdir(parents=True, exist_ok=True)
    mac_folder.rename(windows_folder)
    shutil.rmtree(resources / "fonts/Library")


def add_drawn(resources: Path, version: str) -> None:
    """The templates' pictures and cut layers, drawn with the engine for the system the build runs on, put where this
    system's paths look for it (geomaps/paths.py) for the drawing only. The fonts are where that engine looks while it
    draws: on Windows already, elsewhere moved there after."""
    host_windows = sys.platform.startswith("win")
    if host_windows:
        windows_fonts(resources)
    engine = resources / "engine" / HOST_ENGINE
    borrowed = not engine.exists()
    if borrowed:
        copy(mac.ENGINE / "rustgis-cli", engine)
    try:
        mac.add_drawn(resources, version)
    finally:
        if borrowed:
            engine.unlink()
    if not host_windows:
        windows_fonts(resources)


def publish_shell(out: Path, arch: str, version: str) -> None:
    """The shell, self-contained for the architecture, into `out`."""
    dotnet = shutil.which("dotnet")
    if not dotnet:
        sys.exit("the .NET SDK (dotnet) is not on the PATH: https://dotnet.microsoft.com (10 or later)")
    subprocess.run([dotnet, "publish", str(SHELL), "-c", "Release", "-r", RUNTIME_IDS[arch], "--self-contained", "true",
                    f"-p:Version={version}", "-o", str(out), "--nologo"], check=True, timeout=PUBLISH_SECONDS)
    # What the program never loads: debug symbols, API documentation, and WebView2's WPF control (a WinForms program).
    for pattern in SHELL_UNUSED:
        for leftover in out.glob(pattern):
            leftover.unlink()
    add_shell_licences(dotnet, out, RUNTIME_IDS[arch])


# What the Windows program carries beyond the Mac app's, said at the end of its NOTICE.md.
WINDOWS_NOTICE = """
## Windows 版另外附帶的元件

- .NET 執行環境與 Windows Forms（Microsoft，MIT License）：授權全文與其內含元件的聲明在 `licenses/dotnet/`。
- Microsoft Edge WebView2 SDK（Microsoft，BSD 授權）：授權全文與聲明在 `licenses/webview2/`。畫面由 Windows 內建的
  WebView2 執行環境顯示，該執行環境屬於 Windows，不隨本程式散布。
"""
SHELL_UNUSED = ("*.pdb", "*.xml", "Microsoft.Web.WebView2.Wpf.dll")
WEBVIEW2_PACKAGE = ("microsoft.web.webview2", "1.0.4370.26")      # as Chalkmap.csproj and its lock file have it
RUNTIME_PACKAGE = "microsoft.netcore.app.runtime.{rid}"


def add_shell_licences(dotnet: str, out: Path, rid: str) -> None:
    """The licences of what the publish put beside the shell: the .NET runtime (MIT, with its third-party notices;
    Windows Forms is .NET's, under the same licence) and the WebView2 SDK (BSD-style, with its notices). They come
    from the packages the publish used, in the NuGet folder, at the runtime's version as the program names it."""
    listed = subprocess.run([dotnet, "nuget", "locals", "global-packages", "--list"], capture_output=True, text=True,
                            check=True, timeout=mac.TOOL_SECONDS).stdout
    packages = Path(listed.split(":", 1)[1].strip()) if ":" in listed else Path.home() / ".nuget" / "packages"
    config = json.loads((out / "Chalkmap.runtimeconfig.json").read_text(encoding="utf-8"))
    frameworks = config["runtimeOptions"].get("includedFrameworks", [])
    runtime = next(f["version"] for f in frameworks if f["name"] == "Microsoft.NETCore.App")
    licences = out / "resources" / "licenses"
    pack = packages / RUNTIME_PACKAGE.format(rid=rid) / runtime
    for name, source in (("LICENSE.txt", pack / "LICENSE.TXT"), ("THIRD-PARTY-NOTICES.txt", pack / "THIRD-PARTY-NOTICES.TXT")):
        copy(source, licences / "dotnet" / name)
    webview = packages.joinpath(*WEBVIEW2_PACKAGE)
    for name in ("LICENSE.txt", "NOTICE.txt"):
        copy(webview / name, licences / "webview2" / name)


def build(arch: str, out: Path) -> Path:
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    program = out / "Chalkmap"
    if program.exists():
        shutil.rmtree(program)
    resources = program / "resources"
    for part in ("geomaps", "editor", "VERSION"):
        copy(REPO / part, resources / "app" / part)
    python_version = add_python(arch, resources / "python")
    add_engine(arch, resources / "engine", resources / "licenses/rustgis")
    copy(REPO / "packaging/licenses/python", resources / "licenses/python")
    copy(resources / "python/LICENSE.txt", resources / "licenses/python/LICENSE.cpython.txt")
    for name in mac.OWN_NOTICES:
        copy(REPO / name, resources / "licenses" / name)
    mac.add_fonts(resources)                          # where the engine looks on macOS; add_drawn moves them for Windows
    for source, folder in mac.DATA.items():
        copy(WORK / source, resources / "data" / folder / Path(source).name)
    add_drawn(resources, version)
    if mac.shipped_added_data(resources):
        sys.exit(f"the program would carry data the user adds: {mac.shipped_added_data(resources)}")
    if mac.not_carried(resources):
        sys.exit(f"the program would carry data it must not: {mac.not_carried(resources)}")
    (resources / "licenses/NOTICE.md").write_text(mac.notice(version, python_version, PYTHON_LIBRARIES) + WINDOWS_NOTICE, encoding="utf-8")
    publish_shell(program, arch, version)
    return program


def archive(program: Path, arch: str) -> Path:
    version = (REPO / "VERSION").read_text(encoding="utf-8").strip()
    target = program.parent / ARCHIVE_NAME.format(version=version, arch=arch)
    target.unlink(missing_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zipped:
        for path in sorted(program.rglob("*")):
            if path.is_file():
                zipped.write(path, path.relative_to(program.parent).as_posix())
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arch", choices=sorted(RUNTIME_IDS), default="x64")
    parser.add_argument("--out", type=Path, default=WORKSPACE / "dist")
    parser.add_argument("--no-zip", action="store_true")
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    program = build(args.arch, out)
    sys.stdout.write(f"{program}\n")
    if not args.no_zip:
        sys.stdout.write(f"{archive(program, args.arch)}\n")


if __name__ == "__main__":
    main()
