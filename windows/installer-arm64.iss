#define MyAppName "Live Recorder"
#define MyAppVersion "1.0.0-beta.2"
#define MyAppPublisher "RealkevinRepos"
[Setup]
AppId={{E3A3B0C4-2F77-4D3D-9D91-2E7F8F54B4A1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Live Recorder
DefaultGroupName=Live Recorder
OutputDir=..\Output
OutputBaseFilename=LiveRecorder-Setup-1.0.0-beta.2-arm64
SetupIconFile=assets\LiveRecorder.ico
UninstallDisplayIcon={app}\LiveRecorder.exe
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
PrivilegesRequired=lowest
WizardStyle=modern
CloseApplications=yes
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
[Files]
Source: "..\dist\LiveRecorder\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\Live Recorder"; Filename: "{app}\LiveRecorder.exe"
Name: "{autodesktop}\Live Recorder"; Filename: "{app}\LiveRecorder.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\LiveRecorder.exe"; Description: "Launch Live Recorder"; Flags: postinstall nowait skipifsilent
