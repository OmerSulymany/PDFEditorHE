Unicode true
!include "FileFunc.nsh"
Name "PDFEditorHE"
OutFile "PDFEditorHE.exe"
Icon "icon.ico"
SilentInstall silent
AutoCloseWindow true
RequestExecutionLevel user
VIProductVersion "4.0.3.0"
VIAddVersionKey "ProductName" "PDFEditorHE"
VIAddVersionKey "FileDescription" "PDF Editor HE Launcher"
VIAddVersionKey "FileVersion" "4.0.3.0"
VIAddVersionKey "ProductVersion" "4.0.3"
VIAddVersionKey "LegalCopyright" "PDFEditorHE"
Section
  SetOutPath "$EXEDIR"
  ${GetParameters} $0
  ExecWait '"$EXEDIR\runtime\pythonw.exe" "$EXEDIR\app.py" $0' $1
  IfErrors 0 +2
  MessageBox MB_ICONSTOP "Unable to start PDFEditorHE. Please reinstall the application."
  SetErrorLevel $1
SectionEnd
