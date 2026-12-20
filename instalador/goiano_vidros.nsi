; Instalador do aplicativo Goiano Vidros para Windows (NSIS 3, gratuito para
; qualquer uso, inclusive comercial).
;
; Quem monta o instalador é o GitHub, no workflow
; .github/workflows/instalador-windows.yml, logo depois do "flet build windows".
; Para montar à mão num computador com Windows e NSIS:
;   flet build windows
;   makensis /DVERSAO=0.2.0 /DNOME_EXE=GoianoVidros.exe instalador\goiano_vidros.nsi
; O instalador sai na pasta dist\ (crie a pasta antes).
;
; Os orçamentos e preços não ficam na pasta do programa, e sim na pasta de
; dados do usuário (AppData\Roaming\Goiano Vidros). Atualizar ou desinstalar
; não apaga nada.
;
; Opções de linha de comando:
;   /S          instala sem perguntar nada (se o aplicativo estiver aberto, desiste
;               com o código 2);
;   /ATUALIZAR  usada pelo botão "Procurar atualização" do aplicativo, junto com /S:
;               espera até 90 segundos o aplicativo fechar, instala e abre o
;               aplicativo de novo.

Unicode true
ManifestDPIAware true

!ifndef VERSAO
  !define VERSAO "0.2.0"
!endif
!ifndef NOME_EXE
  !define NOME_EXE "GoianoVidros.exe"
!endif
!ifndef PASTA_APP
  !define PASTA_APP "..\build\windows"
!endif

!define NOME_APP "Goiano Vidros"
!define EMPRESA "Goiano Vidros"
!define DESINSTALADOR "Desinstalar.exe"
!define CHAVE_PROGRAMAS "Software\Microsoft\Windows\CurrentVersion\Uninstall\GoianoVidros"
; Classe das janelas de aplicativos Flutter no Windows (usada para ver se o app está aberto)
!define CLASSE_JANELA "FLUTTER_RUNNER_WIN32_WINDOW"

Name "${NOME_APP}"
OutFile "..\dist\GoianoVidros-Instalador-${VERSAO}.exe"
; Instala só para o usuário atual: não pede senha de administrador.
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\${NOME_APP}"
SetCompressor /SOLID lzma
BrandingText "${NOME_APP} ${VERSAO}"

!include "MUI2.nsh"
!include "FileFunc.nsh"

!define MUI_ICON "icone.ico"
!define MUI_UNICON "icone.ico"
!define MUI_ABORTWARNING

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\${NOME_EXE}"
; A caixa "mostrar leia-me" da última tela vira "criar atalho na área de trabalho"
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Criar atalho na área de trabalho"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION CriarAtalhoAreaDeTrabalho
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "PortugueseBR"

VIProductVersion "${VERSAO}.0"
VIFileVersion "${VERSAO}.0"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "ProductName" "${NOME_APP}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "CompanyName" "${EMPRESA}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "FileDescription" "Instalador do ${NOME_APP}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "FileVersion" "${VERSAO}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "ProductVersion" "${VERSAO}"
VIAddVersionKey /LANG=${LANG_PORTUGUESEBR} "LegalCopyright" "${EMPRESA}"

; Se o aplicativo estiver aberto, os arquivos dele ficam presos e não dá para
; atualizar nem desinstalar. Pede para fechar antes.
;
; Aberto = tem a janela dele, ou o .exe ainda está preso (o programa está
; terminando de fechar). Deixa em $0 "1" se estiver aberto e "0" se não.
!macro FUNCAO_APLICATIVO_ABERTO PREFIXO
  Function ${PREFIXO}AplicativoAberto
    StrCpy $0 "1"
    FindWindow $1 "${CLASSE_JANELA}" "${NOME_APP}"
    IntCmp $1 0 0 fim fim
    IfFileExists "$INSTDIR\${NOME_EXE}" 0 livre
    ClearErrors
    FileOpen $1 "$INSTDIR\${NOME_EXE}" a
    IfErrors fim
    FileClose $1
    livre:
      StrCpy $0 "0"
    fim:
  FunctionEnd
!macroend
!insertmacro FUNCAO_APLICATIVO_ABERTO ""
!insertmacro FUNCAO_APLICATIVO_ABERTO "un."

!macro FUNCAO_APLICATIVO_FECHADO PREFIXO
  Function ${PREFIXO}EsperarAplicativoFechado
    verificar:
      Call ${PREFIXO}AplicativoAberto
      StrCmp $0 "0" fechado
      IfSilent cancelar
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION \
        "O ${NOME_APP} está aberto. Feche o aplicativo e clique em Repetir." \
        IDRETRY verificar
    cancelar:
      Abort
    fechado:
  FunctionEnd
!macroend
!insertmacro FUNCAO_APLICATIVO_FECHADO ""
!insertmacro FUNCAO_APLICATIVO_FECHADO "un."

; "1" quando quem abriu o instalador foi o botão de atualização do aplicativo
Var ATUALIZANDO

; Na atualização pelo aplicativo, ele abre o instalador e fecha em seguida:
; espera até 90 segundos (180 x meio segundo) ele terminar de fechar.
Function EsperarAplicativoSair
  StrCpy $2 0
  repetir:
    Call AplicativoAberto
    StrCmp $0 "0" pronto
    IntOp $2 $2 + 1
    IntCmp $2 180 pronto
    Sleep 500
    Goto repetir
  pronto:
FunctionEnd

Function .onInit
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/ATUALIZAR" $R1
  IfErrors verificar
    StrCpy $ATUALIZANDO "1"
    Call EsperarAplicativoSair
  verificar:
  Call EsperarAplicativoFechado
FunctionEnd

; Depois de atualizar pelo aplicativo, abre o aplicativo de novo
Function .onInstSuccess
  StrCmp $ATUALIZANDO "1" 0 fim
    Exec '"$INSTDIR\${NOME_EXE}"'
  fim:
FunctionEnd

Function un.onInit
  Call un.EsperarAplicativoFechado
FunctionEnd

Function CriarAtalhoAreaDeTrabalho
  CreateShortcut "$DESKTOP\${NOME_APP}.lnk" "$INSTDIR\${NOME_EXE}"
FunctionEnd

Section "Programa"
  ; Apaga a versão anterior do programa, para não sobrar arquivo velho. Só se a
  ; pasta for mesmo do Goiano Vidros (tem o .exe dele). Os dados ficam em AppData.
  IfFileExists "$INSTDIR\${NOME_EXE}" 0 instalar
    RMDir /r "$INSTDIR"
  instalar:

  SetOutPath "$INSTDIR"
  File /r "${PASTA_APP}\*.*"
  WriteUninstaller "$INSTDIR\${DESINSTALADOR}"
  CreateShortcut "$SMPROGRAMS\${NOME_APP}.lnk" "$INSTDIR\${NOME_EXE}"

  ; Aparece em Configurações > Aplicativos, com o botão de desinstalar
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "DisplayName" "${NOME_APP}"
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "DisplayVersion" "${VERSAO}"
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "Publisher" "${EMPRESA}"
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "DisplayIcon" "$INSTDIR\${NOME_EXE}"
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "UninstallString" '"$INSTDIR\${DESINSTALADOR}"'
  WriteRegStr HKCU "${CHAVE_PROGRAMAS}" "QuietUninstallString" '"$INSTDIR\${DESINSTALADOR}" /S'
  WriteRegDWORD HKCU "${CHAVE_PROGRAMAS}" "NoModify" 1
  WriteRegDWORD HKCU "${CHAVE_PROGRAMAS}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${CHAVE_PROGRAMAS}" "EstimatedSize" $0
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\${NOME_APP}.lnk"
  Delete "$DESKTOP\${NOME_APP}.lnk"
  IfFileExists "$INSTDIR\${NOME_EXE}" 0 semPrograma
    RMDir /r "$INSTDIR"
  semPrograma:
  DeleteRegKey HKCU "${CHAVE_PROGRAMAS}"
SectionEnd
