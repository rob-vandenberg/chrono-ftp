; --- Version ------------------------------------------------------------
; chrono-ftp.iss 1.0.71
; --- Version history ----------------------------------------------------
; v1.0.71: The application icon is art/chrono-ftp.svg (G-51): every build makes the package's copy and the Windows icon from it
; v1.0.67: The licence file stands next to the program, for the About window; an update started by Chrono FTP itself runs silently and
;          opens the program again (D-116, D-117)
; v0.0.64: The file names use hyphens: chrono-ftp-<version>-amd64.deb, -x86_64.rpm and -x64-setup.exe (the master scripts)
; v0.0.54: Initial: the Windows setup (Inno Setup 6), made by packaging\build_windows.ps1 (FW-06)
;
; packaging\build_windows.ps1 passes Version (from pyproject.toml) and Source (the program folder Nuitka made). The AppId
; must never change: Windows recognises updates and the uninstaller by it.

#ifndef Version
  #error Version is not given: run packaging\build_windows.ps1
#endif
#ifndef Source
  #error Source is not given: run packaging\build_windows.ps1
#endif

[Setup]
AppId={{B3D7A914-5C62-4E08-9A3F-7D14E6B2C580}
AppName=Chrono FTP
AppVersion={#Version}
AppVerName=Chrono FTP {#Version}
AppPublisher=Rob Vandenberg
AppPublisherURL=https://github.com/rob-vandenberg/chrono-ftp
AppSupportURL=https://github.com/rob-vandenberg/chrono-ftp/issues
DefaultDirName={autopf}\Chrono FTP
DefaultGroupName=Chrono FTP
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputBaseFilename=chrono-ftp-{#Version}-x64-setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\chrono-ftp.exe
UninstallDisplayName=Chrono FTP
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
; Installs for all users (asks for administrator rights); the person may choose to install for themselves only.
PrivilegesRequiredOverridesAllowed=dialog
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
; The licence next to the program: the About window shows this very file (D-116).
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Chrono FTP"; Filename: "{app}\chrono-ftp.exe"
Name: "{autodesktop}\Chrono FTP"; Filename: "{app}\chrono-ftp.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\chrono-ftp.exe"; Description: "{cm:LaunchProgram,Chrono FTP}"; Flags: nowait postinstall skipifsilent
; An update started by Chrono FTP itself (Check for update, D-117) runs silently and opens the program again; never elevated.
Filename: "{app}\chrono-ftp.exe"; Flags: nowait runasoriginaluser; Check: WizardSilent
