# Tries Chalkmap on Windows, before there is a Windows build: everything is downloaded from GitHub into one
# folder, nothing is installed, and the editor opens in the default browser.
#
#   - the program's data, fonts and pictures: the macOS release zip (all but its Python and engine work anywhere)
#   - the program's newest code: this repository's main branch
#   - the engine: rustgis-cli.exe from RustGIS 0.6.0's portable Windows zip (the version packaging/pins.json names)
#   - Python 3.13.18 from python-build-standalone 20261110 (as in pins.json), checked against its SHA256SUMS
#
# Run it from PowerShell (Windows 10 1803 or later, for curl.exe and tar.exe):
#   powershell -ExecutionPolicy Bypass -File try-on-windows.ps1            (the policy is bypassed for this run only)
# Again later, without downloading: add -Offline. To start over, delete the folder (default: %USERPROFILE%\chalkmap-try)
# and %LOCALAPPDATA%\Chalkmap, where the program keeps its cache and the record of the terms agreed to.
# The text is ASCII on purpose: Windows PowerShell 5.1 reads a script without a byte order mark in the local code page.

param(
    [string]$Folder = (Join-Path $env:USERPROFILE "chalkmap-try"),
    [switch]$Offline,
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Release = "https://github.com/twilliamsliu/chalkmap/releases/download/v0.18.0/chalkmap-0.18.0-mac-arm64.zip"
$Main = "https://github.com/twilliamsliu/chalkmap/archive/refs/heads/main.zip"
$PythonRelease = "https://github.com/astral-sh/python-build-standalone/releases/download/20261110"
$PythonVersion = "3.13.18+20261110"
$RustGIS = "https://github.com/opengeos/RustGIS/releases/download/v0.6.0"

$arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "aarch64" } else { "x86_64" }
$pythonFile = "cpython-$PythonVersion-$arch-pc-windows-msvc-install_only_stripped.tar.gz"
$engineFile = "RustGIS-0.6.0-windows-$arch-portable.zip"

$downloads = Join-Path $Folder "downloads"
$root = Join-Path $Folder "Chalkmap"          # laid out as the macOS application's Resources folder
New-Item -ItemType Directory -Force $downloads | Out-Null

function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }

function Fetch($url, $name) {
    $target = Join-Path $downloads $name
    if ($Offline -and (Test-Path $target)) { return $target }
    Write-Host "downloading $name"
    curl.exe -fL --retry 3 -o $target $url
    if ($LASTEXITCODE -ne 0) { throw "could not download $url" }
    return $target
}

function Unpack($archive, $into, [string[]]$skip = @()) {
    if (Test-Path $into) { Remove-Item -Recurse -Force $into }
    New-Item -ItemType Directory -Force $into | Out-Null
    $excludes = foreach ($pattern in $skip) { "--exclude"; $pattern }
    tar.exe -xf $archive -C $into @excludes
    if ($LASTEXITCODE -ne 0) { throw "could not unpack $archive" }
}

Step "This computer: $env:PROCESSOR_ARCHITECTURE ($arch), $([Environment]::OSVersion.VersionString)"

Step "Downloading (about 300 MB the first time)"
$appZip = Fetch $Release "chalkmap-0.18.0-mac-arm64.zip"
$mainZip = Fetch $Main "chalkmap-main.zip"
$pythonTar = Fetch "$PythonRelease/$($pythonFile -replace '\+', '%2B')" $pythonFile
$sums = Fetch "$PythonRelease/SHA256SUMS" "python-SHA256SUMS"
$engineZip = Fetch "$RustGIS/$engineFile" $engineFile

Step "Checking the downloads"
foreach ($file in @($appZip, $mainZip, $pythonTar, $engineZip)) {
    $hash = (Get-FileHash -Algorithm SHA256 $file).Hash.ToLower()
    Write-Host "$hash  $(Split-Path -Leaf $file)"
}
$expected = (Select-String -Path $sums -Pattern ([regex]::Escape($pythonFile)) | Select-Object -First 1).Line.Split(" ")[0].ToLower()
$actual = (Get-FileHash -Algorithm SHA256 $pythonTar).Hash.ToLower()
if (-not $expected) { throw "$pythonFile is not in the release's SHA256SUMS" }
if ($expected -ne $actual) { throw "Python download does not match SHA256SUMS: expected $expected, got $actual" }
Write-Host "Python matches the release's SHA256SUMS" -ForegroundColor Green

Step "Putting the program together in $root"
$work = Join-Path $Folder "unpacked"
# Not the macOS Python and engine (the Python holds symbolic links tar.exe cannot make), nor macOS file attributes.
Unpack $appZip (Join-Path $work "app") @("Chalkmap.app/Contents/Resources/python", "Chalkmap.app/Contents/Resources/engine", "*/._*", "._*")
$resources = Join-Path $work "app\Chalkmap.app\Contents\Resources"
if (Test-Path $root) { Remove-Item -Recurse -Force $root }
Copy-Item -Recurse $resources $root

# The newest code from main, in place of the release's.
Unpack $mainZip (Join-Path $work "main")
$source = Get-ChildItem (Join-Path $work "main") -Directory | Select-Object -First 1
foreach ($part in @("editor", "geomaps")) {
    Remove-Item -Recurse -Force (Join-Path $root "app\$part")
    Copy-Item -Recurse (Join-Path $source.FullName $part) (Join-Path $root "app\$part")
}
Copy-Item -Force (Join-Path $source.FullName "VERSION") (Join-Path $root "app\VERSION")

Unpack $pythonTar (Join-Path $work "python")
Copy-Item -Recurse (Join-Path $work "python\python") (Join-Path $root "python")

# The engine and whatever sits beside it in the portable zip (its libraries and licences).
Unpack $engineZip (Join-Path $work "engine")
$cli = Get-ChildItem -Recurse (Join-Path $work "engine") -Filter "rustgis-cli.exe" | Select-Object -First 1
if (-not $cli) { throw "rustgis-cli.exe is not in $engineFile" }
Copy-Item -Recurse $cli.Directory.FullName (Join-Path $root "engine")

# The engine looks for a user's fonts in %LOCALAPPDATA%\Microsoft\Windows\Fonts (geomaps/engine.py points it here).
$fonts = Join-Path $root "fonts\Microsoft\Windows\Fonts"
New-Item -ItemType Directory -Force $fonts | Out-Null
Copy-Item (Join-Path $root "fonts\Library\Fonts\*") $fonts

Step "Versions"
& (Join-Path $root "python\python.exe") --version
$logo = Join-Path $Folder "engine-check.png"           # the check RustGIS's own release runs on Windows
& (Join-Path $root "engine\rustgis-cli.exe") logo $logo --size 64
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $logo)) { throw "the engine does not run on this computer" }
Write-Host "rustgis-cli.exe runs ($((Get-FileHash -Algorithm SHA256 (Join-Path $root 'engine\rustgis-cli.exe')).Hash.ToLower()))"
Write-Host "Chalkmap code: $(Get-Content (Join-Path $root 'app\VERSION')) from main"

Step "Starting the editor (it opens in your browser; press Ctrl+C here to stop)"
$env:CHALKMAP_RESOURCES = $root
& (Join-Path $root "python\python.exe") -I -B (Join-Path $root "app\editor\server.py") --port $Port --open
