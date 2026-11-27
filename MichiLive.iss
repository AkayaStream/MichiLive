#ifndef AppVersion
  #define AppVersion "1.0.0-rc.1"
#endif
#ifndef WinVersion
  #define WinVersion "1.0.0.0"
#endif
[Setup]
AppId={{6CA00741-9852-4238-B428-C93739141C9F}
AppName=MichiLive
AppVersion={#AppVersion}
AppPublisher=Akaya
DefaultDirName={localappdata}\Programs\MichiLive
DefaultGroupName=MichiLive
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=dist\installer
OutputBaseFilename=MichiLive_Setup_{#AppVersion}
SetupIconFile=assets\michilive_app.ico
UninstallDisplayIcon={app}\MichiLive.exe
VersionInfoVersion={#WinVersion}
VersionInfoProductVersion={#WinVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoCompany=Akaya
VersionInfoDescription=MichiLive Setup
VersionInfoCopyright=Copyright (C) 2026 Akaya
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"; LicenseFile: "legal\MICROSOFT_CODE_EN.txt"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"; LicenseFile: "legal\MICROSOFT_CODE_FR.txt"
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
[Files]
Source: "dist\MichiLive\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\MichiLive"; Filename: "{app}\MichiLive.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\MichiLive"; Filename: "{app}\MichiLive.exe"; WorkingDir: "{app}"; Tasks: desktopicon
[Run]
Filename: "{app}\MichiLive.exe"; Description: "{cm:LaunchProgram,MichiLive}"; Flags: nowait postinstall skipifsilent unchecked

[CustomMessages]
english.RuntimeMissing=Microsoft Visual C++ Redistributable x64 (14.51.36247.0 or newer) is required. Install it from https://aka.ms/vc14/vc_redist.x64.exe and restart setup.
french.RuntimeMissing=Microsoft Visual C++ Redistributable x64 (14.51.36247.0 ou plus recent) est requis. Installez-le depuis https://aka.ms/vc14/vc_redist.x64.exe puis relancez l'installation.

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Installed, Major, Minor, Bld, Rbld: Cardinal;
  Key: String;
  Valid: Boolean;
begin
  Key := 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64';
  Valid := False;
  if RegQueryDWordValue(HKLM64, Key, 'Installed', Installed) and
     RegQueryDWordValue(HKLM64, Key, 'Major', Major) and
     RegQueryDWordValue(HKLM64, Key, 'Minor', Minor) and
     RegQueryDWordValue(HKLM64, Key, 'Bld', Bld) and
     RegQueryDWordValue(HKLM64, Key, 'Rbld', Rbld) then
    Valid := (Installed = 1) and ((Major > 14) or
      ((Major = 14) and ((Minor > 51) or
        ((Minor = 51) and (Bld >= 36247)))));
  Result := '';
  if not Valid then Result := CustomMessage('RuntimeMissing');
end;
