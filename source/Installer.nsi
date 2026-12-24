Unicode true
!include "MUI2.nsh"
!ifndef PAYLOAD
  !error "PAYLOAD must point to the prepared embedded runtime"
!endif
!ifndef OUTPUT
  !error "OUTPUT must be set"
!endif
!ifndef VERSION
  !define VERSION "4.1.0.0"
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
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Section "PDFEditorHE"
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
