; Makes Ultron-Setup.exe. Installs for this user only, so no administrator rights are needed.
#define Version "1.0.0"
[Setup]
AppId={{7C3E7C1B-52B1-4F0E-9B0C-0B6D1A7E51D3}
AppName=Ultron
AppVersion={#Version}
AppPublisher=Swara Kini, Siddhi Patil, Aayush Pathare, Arya Tare
AppPublisherURL=https://voice-agent-capstone.vercel.app
DefaultDirName={autopf}\Ultron
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Ultron-Setup
SetupIconFile=ultron.ico
UninstallDisplayIcon={app}\Ultron.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
[Tasks]
Name: desktopicon; Description: "Put an icon on the desktop"
[Files]
Source: "..\dist\Ultron\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
[Icons]
Name: "{autoprograms}\Ultron"; Filename: "{app}\Ultron.exe"
Name: "{autodesktop}\Ultron"; Filename: "{app}\Ultron.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\Ultron.exe"; Description: "Start Ultron"; Flags: nowait postinstall skipifsilent
[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM Ultron.exe"; Flags: runhidden; RunOnceId: "StopUltron"
Filename: "{sys}\reg.exe"; Parameters: "delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v Ultron /f"; Flags: runhidden; RunOnceId: "NoAutostart"
[Code]
procedure CurUninstallStepChanged(Step: TUninstallStep);
begin
  if (Step = usPostUninstall) and DirExists(ExpandConstant('{userappdata}\Ultron')) then
    if SuppressibleMsgBox('Also delete Ultron''s memory, keys and voice files from this PC?', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(ExpandConstant('{userappdata}\Ultron'), True, True, True);
end;
