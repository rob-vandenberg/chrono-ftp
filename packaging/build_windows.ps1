# --- Version ------------------------------------------------------------
# build_windows.ps1 1.0.79
# --- Version history ----------------------------------------------------
# v1.0.79: All of asyncssh goes in: 2.25 loads its algorithms by name, which Nuitka cannot see, and without them the program does not start
# v1.0.71: The application icon is art/chrono-ftp.svg (G-51): every build makes the package's copy and the Windows icon from it
# v0.0.64: The file names use hyphens: chrono-ftp-<version>-amd64.deb, -x86_64.rpm and -x64-setup.exe (the master scripts)
# v0.0.60: Qt's own translations go into the program folder, so its own buttons come in the chosen language too (D-112)
# v0.0.54: Initial: the Windows program folder and setup.exe (FW-06)
#
# Builds dist\chrono-ftp-<version>-x64-setup.exe: Nuitka makes the program folder (Python, Qt and the program; nothing
# needs to be installed by the person), Inno Setup makes the setup with a Start menu entry and an uninstaller. Chrono FTP
# carries no tool of its own: everything it needs is in the program folder.
# Run in PowerShell: powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
# Needs Python 3.14 (the py launcher) and Inno Setup 6. See packaging\PACKAGING.md.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Version = (Select-String -Path "$Root\pyproject.toml" -Pattern '^version = "(.*)"').Matches[0].Groups[1].Value
$Build = "$Root\build\windows"
$Venv = "$Build\venv"

if (Test-Path $Build) { Remove-Item -Recurse -Force $Build }
New-Item -ItemType Directory -Force -Path $Build, "$Root\dist" | Out-Null
# The application icon is art\chrono-ftp.svg (G-51): the package's copy and the Windows icon are made from it here.
Copy-Item -Force "$Root\art\chrono-ftp.svg" "$Root\src\chrono_ftp\ui\resources\chrono-ftp.svg"
$Icon = "$Build\chrono-ftp.ico"

py -3.14 -m venv $Venv
& "$Venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
# Nuitka 4.3 corrupts compiled inner functions with PySide6 and Python 3.14 (startup crash, Nuitka issue 4081); 4.2.2 is
# the last good version. Move on to a newer one only after checking that the issue is fixed.
& "$Venv\Scripts\python.exe" -m pip install --quiet $Root nuitka==4.2.2 ordered-set zstandard
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
$env:QT_QPA_PLATFORM = "offscreen"
& "$Venv\Scripts\python.exe" "$Root\packaging\make_windows_icon.py" "$Root\art\chrono-ftp.svg" $Icon
Remove-Item Env:QT_QPA_PLATFORM
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Icon)) { throw "the Windows icon could not be made from art\chrono-ftp.svg" }

& "$Venv\Scripts\python.exe" -m nuitka `
    --mode=standalone `
    --assume-yes-for-downloads `
    --enable-plugin=pyside6 `
    --include-qt-plugins=sensible `
    --include-package=chrono_ftp `
    --include-package-data=chrono_ftp `
    --include-package=asyncssh `
    --include-data-files="$Venv\Lib\site-packages\PySide6\translations\qtbase_*.qm=PySide6\translations\" `
    --include-distribution-metadata=chrono-ftp `
    --windows-console-mode=disable `
    --windows-icon-from-ico="$Icon" `
    --product-name="Chrono FTP" `
    --company-name="Chrono FTP" `
    --file-description="Chrono FTP file transfer" `
    --product-version=$Version `
    --file-version=$Version `
    --output-dir=$Build `
    --output-filename=chrono-ftp.exe `
    "$Root\packaging\chrono_ftp_main.py"
if ($LASTEXITCODE -ne 0) { throw "Nuitka failed" }
# Nuitka names the folder after the script; the setup expects chrono-ftp.dist.
Rename-Item "$Build\chrono_ftp_main.dist" "chrono-ftp.dist"

# The program folder must start on its own, with no Python of the system: a start that is still running after 8 seconds is a pass.
$Started = Start-Process -FilePath "$Build\chrono-ftp.dist\chrono-ftp.exe" -PassThru
Start-Sleep -Seconds 8
if ($Started.HasExited) { throw "the program stopped by itself within 8 seconds (exit $($Started.ExitCode))" }
Stop-Process -Id $Started.Id -Force
Write-Host "The program folder starts and keeps running."

$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 (ISCC.exe) was not found" }
& $Iscc "/DVersion=$Version" "/DIconFile=$Icon" "/DSource=$Build\chrono-ftp.dist" "/O$Root\dist" "$Root\packaging\chrono-ftp.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
Write-Host "Built: $Root\dist\chrono-ftp-${Version}-x64-setup.exe"
