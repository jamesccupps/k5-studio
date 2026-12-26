; Inno Setup script for K5Studio-Setup.exe (Inno Setup 6.x).
;
;   iscc /DAppVersion=1.0.0 packaging\K5Studio.iss
;
; packaging/build_windows.py runs this after PyInstaller. It installs for the current Windows user
; only, with no admin prompt, into %LOCALAPPDATA%\Programs\K5 Studio, with a Start menu shortcut and
; an entry in Settings > Apps. Preferences, profiles and backups live in %APPDATA%\K5 Studio and are
; never touched by installing, upgrading or uninstalling.
;
; AppId must never change: it is how Windows (and this installer) recognise an existing
; installation to upgrade in place.

#define AppName "K5 Studio"
#define AppExe "K5Studio.exe"
#define AppMutex "JamesCupps.K5Studio"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{0691F00F-4C5A-4D8A-8B34-E8F0F1F42038}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=James Cupps
AppPublisherURL=https://jamesccupps.github.io/k5-studio/
AppSupportURL=https://github.com/jamesccupps/k5-studio/issues
AppUpdatesURL=https://github.com/jamesccupps/k5-studio/releases
AppCopyright=Copyright (c) James Cupps. MIT license.
VersionInfoVersion={#AppVersion}
VersionInfoDescription={#AppName} Setup
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=K5Studio-Setup
SetupIconFile=..\k5studio\k5studio.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; The app may be in the middle of saving to the keyboard, so it is never closed for the user:
; Setup and the uninstaller ask them to close it.
AppMutex={#AppMutex}
CloseApplications=no
#ifdef Sign
; build_windows.py --package --sign defines Sign and the authenticode sign tool
; (packaging/authenticode.ps1). K5Studio.exe was signed before this ran.
SignTool=authenticode
SignedUninstaller=yes
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; An upgrade replaces the program files wholesale, so nothing older lingers in _internal.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\K5Studio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppMutex}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppMutex}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
