; Inno Setup script for Custom Status Rings. Built by installer\build.ps1, which passes
; /DAppVersion from APP_VERSION in status_ring.py. Installs for the current user (no admin needed).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E0C2B7A-6F7E-4B1E-9B57-3C2D9A1F4E21}
AppName=Custom Status Rings
AppVersion={#AppVersion}
AppVerName=Custom Status Rings {#AppVersion}
AppPublisher=Martin Sleeman
AppPublisherURL=https://github.com/msleeman/Custom-Status-Rings
AppSupportURL=https://github.com/msleeman/Custom-Status-Rings/issues
DefaultDirName={autopf}\Custom Status Rings
DefaultGroupName=Custom Status Rings
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\CustomStatusRings.exe
UninstallDisplayName=Custom Status Rings
OutputDir=..\build\installer
OutputBaseFilename=CustomStatusRings-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\build\dist\CustomStatusRings\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; AppUserModelID matches the one the window sets, so the taskbar shows the shortcut's icon
Name: "{group}\Custom Status Rings"; Filename: "{app}\CustomStatusRings.exe"; AppUserModelID: "CustomStatusRings.App"
Name: "{group}\Uninstall Custom Status Rings"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Custom Status Rings"; Filename: "{app}\CustomStatusRings.exe"; AppUserModelID: "CustomStatusRings.App"; Tasks: desktopicon

[Run]
Filename: "{app}\CustomStatusRings.exe"; Description: "{cm:LaunchProgram,Custom Status Rings}"; Flags: nowait postinstall skipifsilent
