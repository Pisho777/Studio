; Pisho Studio - Inno Setup Installer Script
; Compile with: iscc pishostudio.iss

#define MyAppName "Pisho Studio"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppPublisher "Pisho Studio"
#define MyAppURL "https://github.com/Pisho777/Studio"
#define MyAppExeName "PishoStudio.exe"

[Setup]
AppId={{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=..\dist\installer
OutputBaseFilename=PishoStudio_Setup
SetupIconFile=..\dist\PishoStudio\_internal\assets\icons\icon.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
CloseApplications=yes
RestartApplications=no
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible

[Languages]
Name: "portuguese"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "quicklaunchicon"; Description: "{cm:CreateQuickLaunchIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked; OnlyBelowVersion: 0,6.1

[Files]
Source: "..\dist\PishoStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userappdata}\Microsoft\Internet Explorer\Quick Launch\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: quicklaunchicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[Code]
var
  GlyphLibraryPage: TInputDirWizardPage;

procedure InitializeWizard();
var
  ExistingExternalLib: String;
begin
  // Página opcional posicionada após wpSelectDir para conhecer {app} e usar
  // a biblioteca empacotada (_internal\glyph_library) como padrão seguro,
  // preservando eventual biblioteca externa já configurada pelo usuário.
  GlyphLibraryPage := CreateInputDirPage(wpSelectDir,
    'Configurar Biblioteca de Glifos (Opcional)',
    'Mantenha o caminho padrão empacotado ou selecione uma pasta "Organizados" externa:',
    '',
    False,
    '');
  GlyphLibraryPage.Add('Caminho da biblioteca (padrão = biblioteca empacotada):');
  if RegQueryStringValue(HKCU, 'Software\PishoStudio', 'GlyphLibraryPath', ExistingExternalLib) and DirExists(ExistingExternalLib) then
    GlyphLibraryPage.Values[0] := ExistingExternalLib
  else
    GlyphLibraryPage.Values[0] := '';
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if (PageID = GlyphLibraryPage.ID) and WizardSilent then
    Result := True;
end;

procedure CurPageChanged(CurPageID: Integer);
var
  ExistingExternalLib: String;
begin
  if CurPageID = GlyphLibraryPage.ID then
  begin
    if RegQueryStringValue(HKCU, 'Software\PishoStudio', 'GlyphLibraryPath', ExistingExternalLib) and DirExists(ExistingExternalLib) then
      GlyphLibraryPage.Values[0] := ExistingExternalLib
    else
      GlyphLibraryPage.Values[0] := ExpandConstant('{app}\_internal\glyph_library\input\Organizados');
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  BundledDir: String;
begin
  Result := True;
  if CurPageID = GlyphLibraryPage.ID then
  begin
    BundledDir := ExpandConstant('{app}\_internal\glyph_library\input\Organizados');
    if (GlyphLibraryPage.Values[0] = '') or SameText(GlyphLibraryPage.Values[0], BundledDir) then
    begin
      RegDeleteValue(HKCU, 'Software\PishoStudio', 'GlyphLibraryPath');
    end
    else if not DirExists(GlyphLibraryPage.Values[0]) then
    begin
      MsgBox('A pasta selecionada não existe.', mbError, MB_OK);
      Result := False;
    end
    else
    begin
      // Salvar caminho externo opcional no registro para o app usar
      RegWriteStringValue(HKCU, 'Software\PishoStudio', 'GlyphLibraryPath', GlyphLibraryPage.Values[0]);
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    // Criar estrutura de diretórios graváveis do usuário
    if not DirExists(ExpandConstant('{userappdata}\PishoStudio')) then
      ForceDirectories(ExpandConstant('{userappdata}\PishoStudio'));
    if not DirExists(ExpandConstant('{userappdata}\PishoStudio\output')) then
      ForceDirectories(ExpandConstant('{userappdata}\PishoStudio\output'));
    if not DirExists(ExpandConstant('{userappdata}\PishoStudio\config')) then
      ForceDirectories(ExpandConstant('{userappdata}\PishoStudio\config'));
    if not DirExists(ExpandConstant('{userappdata}\PishoStudio\logs')) then
      ForceDirectories(ExpandConstant('{userappdata}\PishoStudio\logs'));
    if not DirExists(ExpandConstant('{userappdata}\PishoStudio\temp')) then
      ForceDirectories(ExpandConstant('{userappdata}\PishoStudio\temp'));
  end;
end;