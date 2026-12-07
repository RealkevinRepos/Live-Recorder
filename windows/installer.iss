#define MyAppName "Live Recorder"
#define MyAppVersion "1.0.0-beta.1"
#define MyAppPublisher "RealkevinRepos"
[Setup]
AppId={{E3A3B0C4-2F77-4D3D-9D91-2E7F8F54B4A1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Live Recorder
DefaultGroupName=Live Recorder
OutputDir=..\Output
OutputBaseFilename=LiveRecorder-Setup-1.0.0-beta.1-x64
SetupIconFile=assets\LiveRecorder.ico
UninstallDisplayIcon={app}\LiveRecorder.exe
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest
WizardStyle=modern
CloseApplications=yes
[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加快捷方式："; Flags: unchecked
[Files]
Source: "..\dist\LiveRecorder\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\Live Recorder"; Filename: "{app}\LiveRecorder.exe"
Name: "{autodesktop}\Live Recorder"; Filename: "{app}\LiveRecorder.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\LiveRecorder.exe"; Description: "启动 Live Recorder"; Flags: postinstall nowait skipifsilent
