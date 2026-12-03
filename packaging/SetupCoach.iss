#ifndef StageDir
#error StageDir required
#endif
#ifndef Bootstrapper
#error Bootstrapper required
#endif
#ifndef PackageVersion
#define PackageVersion "1.3.0"
#endif
#ifndef PackageFileVersion
#define PackageFileVersion "1.3.0.0"
#endif
#ifndef PackageFileName
#define PackageFileName "SetupCoach-1.3.0-Windows-x64-Setup"
#endif
#ifndef ProductName
#define ProductName "SOMON"
#endif
#ifndef InstallDirectory
#define InstallDirectory "{localappdata}\Programs\SetupCoach"
#endif
#ifndef StartMenuGroup
#define StartMenuGroup "SOMON"
#endif

[Setup]
#ifdef StablePersonalBuild
AppId={{F7B32957-7D3D-41E5-9D90-220000000022}
#else
#ifdef PersonalBuild
AppId={{70FC2A93-EE75-46ED-8C75-220000000001}
#else
AppId={{C7391640-1DB0-4D85-A7EA-5C25C6430FA4}
#endif
#endif
AppName={#ProductName}
AppVersion={#PackageVersion}
VersionInfoVersion={#PackageFileVersion}
VersionInfoProductVersion={#PackageFileVersion}
VersionInfoProductTextVersion={#PackageVersion}
AppPublisher=Setup Pro
DefaultDirName={#InstallDirectory}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename={#PackageFileName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#StageDir}\web\icon.ico
UninstallDisplayIcon={app}\desktop\SetupCoach.exe
DisableProgramGroupPage=yes
CloseApplications=no
RestartApplications=no
AppMutex=Local\SetupCoach.Desktop
UninstallDisplayName={#ProductName}

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
WelcomeLabel2=Este aplicativo armazena preferências e histórico somente neste computador. Em Jogo real, consulta dados locais fornecidos pelo cliente do LoL. A interface do cliente não tem suporte oficial da Riot. Não há aprovação ou registro da Riot verificado para este produto.

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na área de trabalho"; GroupDescription: "Atalhos:"; Flags: unchecked

[Files]
Source: "{#Bootstrapper}"; Flags: dontcopy
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\web\icon.ico"; DestDir: "{app}\desktop"; DestName: "SOMON.ico"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\{#StartMenuGroup}"; Filename: "{app}\desktop\SetupCoach.exe"; WorkingDir: "{app}"; IconFilename: "{app}\desktop\SOMON.ico"; AppUserModelID: "SetupPro.SetupCoach"; Check: CanWriteLaunchShortcut(ExpandConstant('{userprograms}'))
Name: "{userdesktop}\{#StartMenuGroup}"; Filename: "{app}\desktop\SetupCoach.exe"; WorkingDir: "{app}"; IconFilename: "{app}\desktop\SOMON.ico"; AppUserModelID: "SetupPro.SetupCoach"; Check: ShouldCreateDesktopShortcut

[Run]
Filename: "{app}\desktop\SetupCoach.exe"; Description: "Abrir {#ProductName}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebViewKey = 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  BusyMessage = 'O Setup Coach está aberto. Use Encerrar aplicativo no painel ou Encerrar no ícone ao lado do relógio. Depois tente novamente. Fechar a janela apenas recolhe o aplicativo.';

var
  RunningLock: THandle;
  OwnsRunningLock: Boolean;

function OpenExistingLock(FileName: String; Access, Share: LongWord;
  Security: LongWord; Creation, Flags: LongWord; Template: THandle): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function CloseLock(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';

function AcquireCoachLock: Boolean;
var
  LockPath: String;
begin
  Result := True;
  if OwnsRunningLock then exit;
  if CheckForMutexes('Local\SetupCoach.Desktop') then begin
    Result := False;
    exit;
  end;
  LockPath := ExpandConstant('{localappdata}\SetupCoach\running.lock');
  if not FileExists(LockPath) then exit;
  { OPEN_EXISTING, read only, exclusive sharing. Never modify the user's lock
    contents; keep the handle until all application files have been copied. }
  RunningLock := OpenExistingLock(LockPath, $80000000, 0, 0, 3, $80, 0);
  Result := RunningLock <> THandle(-1);
  OwnsRunningLock := Result;
end;

procedure ReleaseCoachLock;
begin
  if OwnsRunningLock then begin
    CloseLock(RunningLock);
    OwnsRunningLock := False;
  end;
end;

function HasDotNet: Boolean;
var
  Release: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM32,
    'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Release);
  if Result then Result := Release >= 394802;
end;

function HasWebView: Boolean;
var
  Version: String;
  PackedVersion: Int64;
begin
  Result := RegQueryStringValue(HKLM32, WebViewKey, 'pv', Version);
  if Result then Result := StrToVersion(Version, PackedVersion);
  if Result then Result := PackedVersion > 0;
  if not Result then begin
    Result := RegQueryStringValue(HKCU, WebViewKey, 'pv', Version);
    if Result then Result := StrToVersion(Version, PackedVersion);
    if Result then Result := PackedVersion > 0;
  end;
end;

function InitializeSetup: Boolean;
begin
  Result := HasDotNet;
  if not Result then
    SuppressibleMsgBox('O Setup Coach precisa do .NET Framework 4.6.2 ou superior. Instale as atualizações do Windows e execute o instalador novamente.', mbError, MB_OK, IDOK);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ExitCode: Integer;
begin
  Result := '';
  if not AcquireCoachLock then begin
    Result := BusyMessage;
    exit;
  end;
  if not HasWebView then begin
    WizardForm.StatusLabel.Caption := 'Instalando o Microsoft WebView2. É necessária uma conexão com a internet...';
    ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
    if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install',
      '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then begin
      Result := 'Não foi possível iniciar a instalação do Microsoft WebView2. Verifique a conexão e tente novamente.';
    end else if not HasWebView then begin
      Result := 'O Microsoft WebView2 ainda não está disponível. Verifique a conexão, instale o WebView2 Runtime Evergreen e execute este instalador novamente. Código: ' + IntToStr(ExitCode);
    end;
    if Result <> '' then ReleaseCoachLock;
  end;
end;

function ShortcutTargets(const ShortcutPath, ExpectedTarget: String): Boolean;
var
  Shell, Shortcut: Variant;
  TargetPath, Arguments: String;
begin
  Result := False;
  if not FileExists(ShortcutPath) then exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Shortcut := Shell.CreateShortcut(ShortcutPath);
    TargetPath := Shortcut.TargetPath;
    Arguments := Shortcut.Arguments;
    Result := (Arguments = '') and
      (CompareText(ExpandFileName(TargetPath), ExpandFileName(ExpectedTarget)) = 0);
  except
    Log('Não foi possível verificar o destino do atalho. Atalho preservado.');
  end;
end;

function CanWriteLaunchShortcut(const Directory: String): Boolean;
var
  ShortcutPath: String;
begin
  ShortcutPath := AddBackslash(Directory) + '{#StartMenuGroup}.lnk';
  Result := not FileExists(ShortcutPath) or
    ShortcutTargets(ShortcutPath, ExpandConstant('{app}\desktop\SetupCoach.exe'));
end;

function ShouldCreateDesktopShortcut: Boolean;
begin
  Result := CanWriteLaunchShortcut(ExpandConstant('{userdesktop}')) and
    (WizardIsTaskSelected('desktopicon') or
      ((CompareText('{#StartMenuGroup}', 'SOMON') = 0) and
       ShortcutTargets(ExpandConstant('{userdesktop}\Setup Coach.lnk'),
         ExpandConstant('{app}\desktop\SetupCoach.exe'))));
end;

procedure RetireLegacyLaunchShortcut(const Directory: String);
var
  OldPath, NewPath, Launcher: String;
begin
  Launcher := ExpandConstant('{app}\desktop\SetupCoach.exe');
  OldPath := AddBackslash(Directory) + 'Setup Coach.lnk';
  NewPath := AddBackslash(Directory) + 'SOMON.lnk';
  if ShortcutTargets(OldPath, Launcher) and ShortcutTargets(NewPath, Launcher) then
    if not DeleteFile(OldPath) then
      Log('Não foi possível remover o atalho antigo do Setup Coach.');
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    try
      if CompareText('{#StartMenuGroup}', 'SOMON') = 0 then begin
        RetireLegacyLaunchShortcut(ExpandConstant('{userdesktop}'));
        RetireLegacyLaunchShortcut(ExpandConstant('{userprograms}'));
      end;
    finally
      ReleaseCoachLock;
    end;
  end;
end;

procedure DeinitializeSetup;
begin
  ReleaseCoachLock;
end;

function InitializeUninstall: Boolean;
begin
  Result := AcquireCoachLock;
  if not Result then
    SuppressibleMsgBox(BusyMessage, mbError, MB_OK, IDOK);
end;

procedure RemoveOwnedNotificationShortcut;
var
  ShortcutPath, TargetPath, AppPath: String;
  Shell, Shortcut: Variant;
begin
  ShortcutPath := ExpandConstant('{userprograms}\Setup Coach Local.lnk');
  if not FileExists(ShortcutPath) then exit;
  try
    Shell := CreateOleObject('WScript.Shell');
    Shortcut := Shell.CreateShortcut(ShortcutPath);
    TargetPath := ExpandFileName(Shortcut.TargetPath);
    AppPath := AddBackslash(ExpandFileName(ExpandConstant('{app}')));
    if CompareText(TargetPath, AppPath + 'INICIAR.bat') = 0 then
      DeleteFile(ShortcutPath);
  except
    Log('Não foi possível verificar o atalho de notificações; atalho preservado.');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveOwnedNotificationShortcut;
  { User history, settings, builds, caches and WebView profile are preserved. }
end;

procedure DeinitializeUninstall;
begin
  ReleaseCoachLock;
end;
