; Instalador do aplicativo Goiano Vidros para Windows (Inno Setup 6).
;
; Quem monta o instalador é o GitHub, no workflow
; .github/workflows/instalador-windows.yml, logo depois do "flet build windows".
; Para montar à mão num computador com Windows e Inno Setup:
;   flet build windows
;   iscc /DVersao=0.1.0 /DNomeExe=GoianoVidros.exe instalador\goiano_vidros.iss
; O instalador sai na pasta dist\.
;
; Os orçamentos e preços não ficam na pasta do programa, e sim na pasta de
; dados do usuário (AppData). Por isso atualizar ou desinstalar não apaga nada.

#ifndef Versao
  #define Versao "0.1.0"
#endif
#ifndef NomeExe
  #define NomeExe "GoianoVidros.exe"
#endif
#ifndef PastaApp
  #define PastaApp "..\build\windows"
#endif

#define NomeApp "Goiano Vidros"

[Setup]
; O AppId identifica o programa no Windows. Não mude: com outro AppId a versão
; nova é instalada como um segundo programa, em vez de substituir a anterior.
AppId={{7386430C-10CC-439B-8308-C18D16A73C50}
AppName={#NomeApp}
AppVersion={#Versao}
AppVerName={#NomeApp} {#Versao}
AppPublisher=Goiano Vidros
VersionInfoVersion={#Versao}
VersionInfoCompany=Goiano Vidros
VersionInfoDescription=Instalador do aplicativo Goiano Vidros
; Instala só para o usuário atual: não pede senha de administrador.
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#NomeApp}
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=GoianoVidros-Instalador-{#Versao}
SetupIconFile=icone.ico
UninstallDisplayIcon={app}\{#NomeExe}
UninstallDisplayName={#NomeApp}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "atalho"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#PastaApp}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#NomeApp}"; Filename: "{app}\{#NomeExe}"
Name: "{autodesktop}\{#NomeApp}"; Filename: "{app}\{#NomeExe}"; Tasks: atalho

[Run]
Filename: "{app}\{#NomeExe}"; Description: "{cm:LaunchProgram,{#NomeApp}}"; Flags: nowait postinstall skipifsilent
