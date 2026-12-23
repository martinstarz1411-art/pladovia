; Installer for the current user, no administrator rights. Called by build.py with /D definitions.
; User data (%USERPROFILE%\<data folder>) is created by the program itself and is kept when uninstalling.
[Setup]
AppId={{{#AppGuid}}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
AppCopyright={#Copyright}
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile={#SrcDir}\LICENSE.txt
OutputDir={#OutDir}
OutputBaseFilename={#OutName}
SetupIconFile={#Icon}
UninstallDisplayIcon={app}\{#ExeName}.exe
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
CloseApplications=yes
ChangesAssociations=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.Manual=Manual
de.Manual=Anleitung
en.Runtime={#AppName} needs the free "Microsoft Visual C++ Redistributable (x64)", which is missing on this PC or too old. Without it the program does not start.%n%nOpen the official Microsoft download now? The setup continues in the meantime.
de.Runtime={#AppName} braucht das kostenlose „Microsoft Visual C++ Redistributable (x64)“. Es fehlt auf diesem PC oder ist zu alt. Ohne diese Laufzeit startet das Programm nicht.%n%nJetzt den offiziellen Download von Microsoft öffnen? Die Installation läuft währenddessen weiter.
en.OpenWith=Offer {#AppName} in the "Open with" menu for GB, GBC, GBA and NDS files
de.OpenWith={#AppName} im Menü „Öffnen mit“ für GB-, GBC-, GBA- und NDS-Dateien anbieten

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "openwith"; Description: "{cm:OpenWith}"; Flags: unchecked

[InstallDelete]
; remove program files of an earlier version, never user data
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SrcDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
Root: HKCU; Subkey: "Software\Classes\Applications\{#ExeName}.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#AppName}"; Flags: uninsdeletekey; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#ExeName}.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#ExeName}.exe"" ""%1"""; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#ExeName}.exe\SupportedTypes"; ValueType: string; ValueName: ".gb"; ValueData: ""; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#ExeName}.exe\SupportedTypes"; ValueType: string; ValueName: ".gbc"; ValueData: ""; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#ExeName}.exe\SupportedTypes"; ValueType: string; ValueName: ".gba"; ValueData: ""; Tasks: openwith
Root: HKCU; Subkey: "Software\Classes\Applications\{#ExeName}.exe\SupportedTypes"; ValueType: string; ValueName: ".nds"; ValueData: ""; Tasks: openwith

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#ExeName}.exe"
Name: "{group}\{cm:Manual}"; Filename: "{app}\{#ManualEn}"; Languages: en
Name: "{group}\{cm:Manual}"; Filename: "{app}\{#ManualDe}"; Languages: de
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#ExeName}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: postinstall skipifsilent nowait; Check: RuntimeReady

[Code]
#ifdef RuntimeMin
function FileReady(const Name: String): Boolean;
var
  Found, Needed: Int64;
begin
  Result := GetPackedVersion(ExpandConstant('{sys}\') + Name, Found) and StrToVersion('{#RuntimeMin}', Needed)
    and (ComparePackedVersion(Found, Needed) >= 0);
  Log('Runtime ' + Name + ': ' + VersionToStr(Found));
end;

function RuntimeReady: Boolean;
begin
  Result := FileReady('vcruntime140.dll') and FileReady('vcruntime140_1.dll') and FileReady('msvcp140.dll');
end;

function InitializeSetup: Boolean;
var
  Code: Integer;
begin
  Result := True;
  if not RuntimeReady then
  begin
    Log('Runtime missing or too old');
    if SuppressibleMsgBox(CustomMessage('Runtime'), mbConfirmation, MB_YESNO, IDNO) = IDYES then
      ShellExec('open', '{#RuntimeUrl}', '', '', SW_SHOWNORMAL, ewNoWait, Code);
  end;
end;
#else
function RuntimeReady: Boolean;
begin
  Result := True;
end;
#endif
