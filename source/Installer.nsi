Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!ifndef PAYLOAD
  !error "PAYLOAD must point to the prepared embedded runtime"
!endif
!ifndef OUTPUT
  !error "OUTPUT must be set"
!endif
!ifndef VERSION
  !define VERSION "4.1.1.0"
!endif
Name "PDFEditorHE"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\PDFEditorHE"
InstallDirRegKey HKCU "Software\PDFEditorHE" "InstallDir"
RequestExecutionLevel user
SetCompressor /SOLID lzma
Icon "icon.ico"
UninstallIcon "icon.ico"
VIProductVersion "${VERSION}"
VIAddVersionKey "ProductName" "PDFEditorHE"
VIAddVersionKey "FileDescription" "PDFEditorHE Windows Setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "PDFEditorHE"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\PDFEditorHE.exe"
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ; Hold this handle until the process exits. Never terminate another editor.
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\PDFEditorHE.StandaloneSetup") p.r2 ?e'
  Pop $3
  IntCmp $3 183 duplicate
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/WAITPID=" $1
  IfErrors finished
  StrCmp $1 "" finished
  ; SYNCHRONIZE only. Older installations do not pass a PID.
  System::Call 'kernel32::OpenProcess(i 0x00100000, i 0, i r1) p.r2'
  StrCmp $2 0 finished
  System::Call 'kernel32::WaitForSingleObject(p r2, i 15000) i.r3'
  System::Call 'kernel32::CloseHandle(p r2)'
  Goto finished
duplicate:
  MessageBox MB_ICONINFORMATION|MB_OK "PDFEditorHE setup is already running." /SD IDOK
  SetErrorLevel 1618
  Quit
finished:
  ClearErrors
FunctionEnd

; Probe the selected installation without truncating or deleting anything.
!macro CheckInUse relativePath
  StrCpy $0 "$INSTDIR\${relativePath}"
  ${If} ${FileExists} "$0"
    System::Call 'kernel32::CreateFileW(w r0, i 0x40000000, i 0, p 0, i 3, i 0x80, p 0) p.r1'
    IntCmp $1 -1 busy
    System::Call 'kernel32::CloseHandle(p r1)'
  ${EndIf}
!macroend
Function WaitForEditor
  Push $0
  Push $1
  Push $2
retry:
  StrCpy $2 40
probe:
  !insertmacro CheckInUse "PDFEditorHE.exe"
  !insertmacro CheckInUse "runtime\python312.dll"
  !insertmacro CheckInUse "runtime\pythonw.exe"
  !insertmacro CheckInUse "runtime\python.exe"
  !insertmacro CheckInUse "runtime\Lib\site-packages\PySide6\Qt6Core.dll"
  Pop $2
  Pop $1
  Pop $0
  ClearErrors
  Return
busy:
  Sleep 200
  IntOp $2 $2 - 1
  IntCmp $2 0 blocked blocked probe
blocked:
  MessageBox MB_ICONEXCLAMATION|MB_RETRYCANCEL "Save your work and close all PDFEditorHE windows. Then click Retry. If the file remains locked, check write access.$\r$\n$\r$\nשמור את העבודה וסגור את כל חלונות PDFEditorHE. לאחר מכן לחץ על נסה שנית. אם הקובץ עדיין נעול, בדוק הרשאות כתיבה.$\r$\n$\r$\n$0" /SD IDCANCEL IDRETRY retry
  SetErrorLevel 32
  Quit
FunctionEnd

Section "PDFEditorHE"
  Call WaitForEditor
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  File /r "${PAYLOAD}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\PDFEditorHE"
  CreateShortcut "$SMPROGRAMS\PDFEditorHE\PDFEditorHE.lnk" "$INSTDIR\PDFEditorHE.exe" "" "$INSTDIR\icon.ico"
  CreateShortcut "$DESKTOP\PDFEditorHE.lnk" "$INSTDIR\PDFEditorHE.exe" "" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "Software\PDFEditorHE" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "DisplayName" "PDFEditorHE"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "Publisher" "OmerSul"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "NoModify" 1
  WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE" "NoRepair" 1
  WriteRegStr HKCU "Software\Classes\PDFEditorHE.Document" "" "PDF document (PDFEditorHE)"
  WriteRegStr HKCU "Software\Classes\PDFEditorHE.Document\DefaultIcon" "" '"$INSTDIR\icon.ico"'
  WriteRegStr HKCU "Software\Classes\PDFEditorHE.Document\shell\open\command" "" '"$INSTDIR\PDFEditorHE.exe" "%1"'
  WriteRegStr HKCU "Software\Classes\.pdf\OpenWithProgids" "PDFEditorHE.Document" ""
  WriteRegStr HKCU "Software\Classes\Applications\PDFEditorHE.exe\SupportedTypes" ".pdf" ""
  WriteRegStr HKCU "Software\Classes\Applications\PDFEditorHE.exe\shell\open\command" "" '"$INSTDIR\PDFEditorHE.exe" "%1"'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)' 
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\PDFEditorHE.lnk"
  Delete "$SMPROGRAMS\PDFEditorHE\PDFEditorHE.lnk"
  RMDir "$SMPROGRAMS\PDFEditorHE"
  Delete "$INSTDIR\PDFEditorHE.exe"
  Delete "$INSTDIR\app.py"
  Delete "$INSTDIR\cloud.py"
  Delete "$INSTDIR\pdf_core.py"
  Delete "$INSTDIR\i18n.py"
  Delete "$INSTDIR\i18n_table.py"
  Delete "$INSTDIR\i18n_table_tools.py"
  Delete "$INSTDIR\theme.py"
  Delete "$INSTDIR\tools.py"
  Delete "$INSTDIR\tools_ui.py"
  Delete "$INSTDIR\updates.py"
  Delete "$INSTDIR\printing.py"
  Delete "$INSTDIR\print_layout.py"
  Delete "$INSTDIR\signatures.py"
  Delete "$INSTDIR\page_canvas.py"
  Delete "$INSTDIR\external_print.py"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\LICENSE-GPL-3.txt"
  Delete "$INSTDIR\LICENSE-LGPL-3.txt"
  Delete "$INSTDIR\THIRD-PARTY-NOTICES.md"
  Delete "$INSTDIR\requirements-lock-win-x64.txt"
  Delete "$INSTDIR\Privacy-Policy.html"
  RMDir /r "$INSTDIR\runtime"
  RMDir /r "$INSTDIR\__pycache__"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegValue HKCU "Software\Classes\.pdf\OpenWithProgids" "PDFEditorHE.Document"
  DeleteRegKey HKCU "Software\Classes\PDFEditorHE.Document"
  DeleteRegKey HKCU "Software\Classes\Applications\PDFEditorHE.exe"
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFEditorHE"
  DeleteRegValue HKCU "Software\PDFEditorHE" "InstallDir"
  DeleteRegKey /ifempty HKCU "Software\PDFEditorHE"
SectionEnd
