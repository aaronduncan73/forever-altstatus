; Inno Setup script for ForeverAltStatus-Setup.exe, built by .github/workflows/release.yml:
;   $id = (python -c "from forever_app.window import theme; print(theme.APP_USER_MODEL_ID)").Trim()
;   iscc "/DAppUserModelID=$id" /DAppVersion=1.41.0 /DSource=release .github\installer.iss
; A per-user install (no administrator rights) into
; %LOCALAPPDATA%\Programs\Forever Alt Status. That folder is the user's own, so the
; program keeps its settings, notes, caches and pictures beside itself as it always has;
; an upgrade replaces only the program's files and an uninstall leaves those behind.

#ifndef AppUserModelID
  #error Pass /DAppUserModelID from theme.APP_USER_MODEL_ID
#endif
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Source
  #define Source "release"
#endif

[Setup]
AppId={{BEDA4300-437A-431E-A86B-FB374C9BC79C}
AppName=Forever Alt Status
AppVersion={#AppVersion}
AppVerName=Forever Alt Status {#AppVersion}
AppPublisher=aaronduncan73
AppPublisherURL=https://github.com/aaronduncan73/forever-altstatus
AppSupportURL=https://github.com/aaronduncan73/forever-altstatus/issues
AppUpdatesURL=https://github.com/aaronduncan73/forever-altstatus/releases
DefaultDirName={localappdata}\Programs\Forever Alt Status
DefaultGroupName=Forever Alt Status
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=ForeverAltStatus-Setup
SetupIconFile=..\ForeverAltStatus.ico
UninstallDisplayIcon={app}\Forever Alt Status.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
LicenseFile=..\LICENSE

[Tasks]
Name: "startmenuicon"; Description: "Make a Start menu entry"; GroupDescription: "Shortcuts:"
Name: "desktopicon"; Description: "Make a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\{#Source}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Program files an older version had that this one doesn't (data and _internal are rebuilt).
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\data"

[Icons]
Name: "{group}\Forever Alt Status"; Filename: "{app}\Forever Alt Status.exe"; IconFilename: "{app}\Forever Alt Status.exe"; AppUserModelID: "{#AppUserModelID}"; Tasks: startmenuicon
Name: "{group}\Uninstall Forever Alt Status"; Filename: "{uninstallexe}"; Tasks: startmenuicon
Name: "{userdesktop}\Forever Alt Status"; Filename: "{app}\Forever Alt Status.exe"; IconFilename: "{app}\Forever Alt Status.exe"; AppUserModelID: "{#AppUserModelID}"; Tasks: desktopicon

[Run]
Filename: "{app}\Forever Alt Status.exe"; Description: "Start Forever Alt Status"; Flags: nowait postinstall skipifsilent
; After an automatic update (silent), start it again.
Filename: "{app}\Forever Alt Status.exe"; Flags: nowait; Check: WizardSilent
