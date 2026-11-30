; 화성 AI 통화·회의비서 - Windows 설치 파일 정의
#define AppName "화성 AI 통화·회의비서"
#define AppVersion "0.2.0"
#define AppPublisher "화성시"
#define AppExeName "HwaseongAICallMeetingAssistant.exe"

[Setup]
AppId={{D4F09275-9B67-4A77-BE9C-CDEFA2744590}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\Hwaseong AI Call Meeting Assistant
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer-output
OutputBaseFilename=화성_AI_통화회의비서_설치파일_v0.2.0
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExeName}

[Languages]
Name: "korean"; MessagesFile: "compiler:Languages\Korean.isl"

[Files]
Source: "package-dist-v2\HwaseongAICallMeetingAssistant\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "바탕 화면에 바로가기 만들기"; GroupDescription: "추가 아이콘:"; Flags: unchecked

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{#AppName} 실행"; Flags: nowait postinstall skipifsilent

[Code]
procedure InitializeWizard;
begin
  WizardForm.WelcomeLabel1.Caption := '화성 AI 통화·회의비서 설치'
  WizardForm.WelcomeLabel2.Caption := '이 프로그램은 PC 내부에서 음성을 분석합니다.' + #13#10 + '설치 후 실행하면 기본 브라우저에서 서비스가 열립니다.';
end;
