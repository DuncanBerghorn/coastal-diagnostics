Unicode True
RequestExecutionLevel user
Name "Coastal Diagnostics"
OutFile "MakeUninstaller.exe"
SetCompressor lzma
Icon "../windows/Lighthouse.ico"
UninstallIcon "../windows/Lighthouse.ico"
VIProductVersion "4.2.0.0"
VIAddVersionKey /LANG=1033 "ProductName" "Coastal Diagnostics"
VIAddVersionKey /LANG=1033 "ProductVersion" "4.2.0"
VIAddVersionKey /LANG=1033 "FileVersion" "4.2.0"
VIAddVersionKey /LANG=1033 "FileDescription" "Uninstall Coastal Diagnostics"
VIAddVersionKey /LANG=1033 "LegalCopyright" "Duncan Berghorn"
; Build-only generator. The uninstaller shows its own review and result dialogs.
SilentInstall silent
SilentUnInstall silent
Section
    WriteUninstaller "$EXEDIR\Uninstall.exe"
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File "RemoveCoastal.exe"
    ClearErrors
    ExecWait '"$PLUGINSDIR\RemoveCoastal.exe" "$INSTDIR"' $0
    IfErrors failed
    StrCmp $0 2 cancelled
    StrCmp $0 1 failedHelper
    StrCmp $0 0 clean
    StrCmp $0 10 clean
    StrCmp $0 3 clean failed
  clean:
    ClearErrors
    Delete "$INSTDIR\Uninstall.exe"
    IfErrors failed
    RMDir "$INSTDIR"
    StrCmp $INSTDIR "$LOCALAPPDATA\Programs\Coastal Diagnostics\4.2.0\Coastal" 0 done
    RMDir "$LOCALAPPDATA\Programs\Coastal Diagnostics\4.2.0"
    RMDir "$LOCALAPPDATA\Programs\Coastal Diagnostics"
  done:
    StrCmp $0 3 partial
    IfFileExists "$INSTDIR\*.*" remains
    StrCmp $0 10 erased
    MessageBox MB_OK|MB_ICONINFORMATION "Coastal Diagnostics was uninstalled. Your local history was kept."
    SetErrorLevel 0
    Quit
  erased:
    MessageBox MB_OK|MB_ICONINFORMATION "Coastal Diagnostics and your local history were removed."
    SetErrorLevel 0
    Quit
  remains:
    MessageBox MB_OK|MB_ICONINFORMATION "Some items remain in $INSTDIR. Review that folder for personal or modified files."
  partial:
    SetErrorLevel 3
    Quit
  cancelled:
    SetErrorLevel 2
    Quit
  failed:
    MessageBox MB_OK|MB_ICONEXCLAMATION "Could not finish uninstalling. Check that the app is closed and that you can write to $INSTDIR."
  failedHelper:
    SetErrorLevel 1
SectionEnd
