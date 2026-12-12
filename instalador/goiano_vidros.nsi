; Instalador do aplicativo Goiano Vidros para Windows (NSIS 3, gratuito para
; qualquer uso, inclusive comercial).
;
; Quem monta o instalador é o GitHub, no workflow
; .github/workflows/instalador-windows.yml, logo depois do "flet build windows".
; Para montar à mão num computador com Windows e NSIS:
;   flet build windows
;   makensis /DVERSAO=0.1.0 /DNOME_EXE=GoianoVidros.exe instalador\goiano_vidros.nsi
; O instalador sai na pasta dist\ (crie a pasta antes).
;
; Os orçamentos e preços não ficam na pasta do programa, e sim na pasta de
; dados do usuário (AppData\Roaming\Goiano Vidros). Atualizar ou desinstalar
; não apaga nada.

Unicode true
ManifestDPIAware true

!ifndef VERSAO
  !define VERSAO "0.1.0"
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
!macro FUNCAO_APLICATIVO_FECHADO PREFIXO
  Function ${PREFIXO}EsperarAplicativoFechado
    verificar:
      FindWindow $0 "${CLASSE_JANELA}" "${NOME_APP}"
      IntCmp $0 0 fechado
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

Function .onInit
  Call EsperarAplicativoFechado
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
