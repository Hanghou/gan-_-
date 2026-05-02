; SolarFlux 太阳能热流密度测量系统安装脚本
; 公司：努美科技有限公司
; 网址：https://www.nmerry.com/

#define MyAppName "SolarFlux"
#define MyAppVersion "1.02"
#define MyAppPublisher "努美科技有限公司"
#define MyAppURL "https://www.nmerry.com/"
#define MyAppExeName "SolarFluxGUI.exe"

[Setup]
; 应用程序唯一标识符
AppId={{0EEB4E32-3258-4A4B-85F6-DCA443D11901}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}

; 安装目录
DefaultDirName={autopf}\SolarFlux
DefaultGroupName={#MyAppName}

; 图标设置
UninstallDisplayIcon={app}\logo_correct.ico
SetupIconFile=solarflux\logo_correct.ico

; 架构设置 - 64位
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

; 输出设置
OutputDir=Output
OutputBaseFilename=SolarFlux_Setup_v{#MyAppVersion}
SolidCompression=yes
Compression=lzma2/max

; 界面设置
WizardStyle=modern
DisableProgramGroupPage=yes

; 权限设置
PrivilegesRequired=admin

; 其他设置
AllowNoIcons=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; 主程序文件
Source: "solarflux\dist\SolarFluxGUI.exe"; DestDir: "{app}"; Flags: ignoreversion
; 图标文件
Source: "solarflux\logo_correct.ico"; DestDir: "{app}"; Flags: ignoreversion
; 如果有其他必要文件，在这里添加
; Source: "solarflux\dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; 开始菜单图标
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\logo_correct.ico"
Name: "{group}\卸载 {#MyAppName}"; Filename: "{uninstallexe}"
; 桌面图标
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\logo_correct.ico"; Tasks: desktopicon

[Run]
; 安装完成后运行程序
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; 卸载时删除的文件
Type: filesandordirs; Name: "{app}"

[Code]
// 检测是否已安装旧版本
function InitializeSetup(): Boolean;
var
  ResultCode: Integer;
  UninstallString: String;
begin
  Result := True;
  
  // 检查是否已安装
  if RegQueryStringValue(HKLM, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{0EEB4E32-3258-4A4B-85F6-DCA443D11901}_is1', 
    'UninstallString', UninstallString) then
  begin
    if MsgBox('检测到已安装旧版本，是否先卸载？', mbConfirmation, MB_YESNO) = IDYES then
    begin
      Exec(RemoveQuotes(UninstallString), '/SILENT', '', SW_SHOW, ewWaitUntilTerminated, ResultCode);
      Result := True;
    end
    else
    begin
      Result := False;
    end;
  end;
end;
