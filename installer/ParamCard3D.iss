; ParamCard3D installer script (Inno Setup 7, simplified Chinese)
; Build:  iscc ParamCard3D.iss  ->  ..\dist\ParamCard3D_1.0.0_setup.exe
; Inputs: ..\dist\ParamCard3D\*         (PyInstaller onedir build)
;         ..\dist\ParamCard_AI_Kit.zip  (AI authoring kit, installed into {app}\data\AI_Kit)

#define MyAppName "设备参数卡 3D 预览"
#define MyAppVersion "1.0.0"
#define MyAppExeName "ParamCard3D.exe"
#define MyAppId "{{8F3C2A61-5B7D-4E9A-B2C4-6D1E9F7A3C58}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=ParamCard3D
DefaultDirName={autopf}\ParamCard3D
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
InfoBeforeFile=安装说明.txt
OutputDir=..\dist
OutputBaseFilename=ParamCard3D_1.0.0_setup
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=1.0.0.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion=1.0.0.0
VersionInfoDescription={#MyAppName} 安装程序
VersionInfoOriginalFileName=ParamCard3D_1.0.0_setup.exe

[Languages]
; Inno Setup 7 ships the official Simplified Chinese messages file
Name: "chs"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："

[Files]
; 1) the app itself (exe + _internal runtime + 使用说明.txt)
Source: "..\dist\ParamCard3D\*"; DestDir: "{app}"; Excludes: "data\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; 2) AI authoring kit -> program work folder {app}\data\AI_Kit\ParamCard_AI_Kit.zip
Source: "..\dist\ParamCard_AI_Kit.zip"; DestDir: "{app}\data\AI_Kit"; DestName: "ParamCard_AI_Kit.zip"; Flags: ignoreversion

[Dirs]
; work-folder subdirs exist right after install; uninstaller leaves user data alone
Name: "{app}\data"; Flags: uninsneveruninstall
Name: "{app}\data\cards"; Flags: uninsneveruninstall
Name: "{app}\data\detail"; Flags: uninsneveruninstall
Name: "{app}\data\out"; Flags: uninsneveruninstall

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
Name: "{group}\程序工作文件夹（含 AI 规范包）"; Filename: "{app}\data"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; only files the installer created outside the [Files] list; user cards/detail/out stay
Type: dirifempty; Name: "{app}\data\AI_Kit"
Type: dirifempty; Name: "{app}\data"
