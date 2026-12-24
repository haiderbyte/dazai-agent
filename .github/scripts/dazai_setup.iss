; Dazai Agent Windows installer (Inno Setup 6).
; Version and paths come from the environment set by the workflow:
;   DAZAI_VERSION, DAZAI_SOURCE_DIR, DAZAI_ICON, DAZAI_OUTPUT_DIR

#define AppVersion GetEnv("DAZAI_VERSION")
#define SourceDir GetEnv("DAZAI_SOURCE_DIR")
#define IconFile GetEnv("DAZAI_ICON")
#define OutputDir GetEnv("DAZAI_OUTPUT_DIR")

[Setup]
AppId={{B7E3B0B2-6B7C-4E9E-9D3A-2F4B8D6A9C11}
AppName=Dazai Agent
AppVersion={#AppVersion}
AppVerName=Dazai Agent {#AppVersion}
AppPublisher=Dazai Agent
AppPublisherURL=https://github.com/haiderbyte/dazai-agent
DefaultDirName={localappdata}\Programs\DazaiAgent
DefaultGroupName=Dazai Agent
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=DazaiAgent-Setup-{#AppVersion}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\resources\icon.ico
UninstallDisplayName=Dazai Agent
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: checkedonce

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Dazai Agent"; Filename: "{app}\DazaiAgent.exe"; IconFilename: "{app}\resources\icon.ico"
Name: "{group}\Uninstall Dazai Agent"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Dazai Agent"; Filename: "{app}\DazaiAgent.exe"; IconFilename: "{app}\resources\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\DazaiAgent.exe"; Description: "Launch Dazai Agent"; Flags: nowait postinstall skipifsilent
