# Build the Windows program and its installer.
#
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
#
# Needs (once):  py -m pip install -r requirements.txt pyinstaller
#                winget install JRSoftware.InnoSetup
# Writes:        build\dist\CustomStatusRings\CustomStatusRings.exe   (the program folder)
#                build\installer\CustomStatusRings-Setup-<version>.exe (the installer)
# The version comes from APP_VERSION in status_ring.py.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$version = (Select-String -Path status_ring.py -Pattern '^APP_VERSION = "([^"]+)"').Matches[0].Groups[1].Value
if (-not $version) { throw "APP_VERSION not found in status_ring.py" }
Write-Host "Custom Status Rings $version"

# 1. The program: a folder with CustomStatusRings.exe and everything it needs (no Python required).
#    The data files go next to status_ring.py inside the bundle, where the program looks for them.
$sep = ";"
py -m PyInstaller --noconfirm --clean --windowed `
    --name CustomStatusRings `
    --icon "$root\assets\icon.ico" `
    --add-data "$root\Default.txt$sep." `
    --add-data "$root\assets\icon.png$($sep)assets" `
    --add-data "$root\templates\bambu_a1_project_settings.json$($sep)templates" `
    --add-data "$root\examples$($sep)examples" `
    --add-data "$root\LICENSE$sep." `
    --distpath "$root\build\dist" --workpath "$root\build\work" --specpath "$root\build" `
    "$root\status_ring.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

# 2. The installer (Inno Setup): Start menu shortcut, optional desktop shortcut, uninstaller.
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup not found: winget install JRSoftware.InnoSetup" }
& $iscc "/DAppVersion=$version" "$root\installer\CustomStatusRings.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }

Get-ChildItem "$root\build\installer\*.exe" | ForEach-Object { Write-Host "Installer: $($_.FullName) ($([math]::Round($_.Length / 1MB, 1)) MB)" }
