; Automatically add/remove STT Typer Pro's install directory in the user's PATH
; environment variable so `stt-typer` works from any terminal or shortcut right
; after installation on Windows.

!macro NSIS_HOOK_POSTINSTALL
  nsExec::ExecToLog 'powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -Command "$$d = \"$INSTDIR\".TrimEnd(\"\\\"); $$p = [Environment]::GetEnvironmentVariable(\"Path\", \"User\"); if (-not $$p) { $$p = \"\" }; $$parts = @($$p -split \";\" | ForEach-Object { $$_.Trim() } | Where-Object { $$_ -ne \"\" }); if (-not ($$parts | Where-Object { $$_.TrimEnd(\"\\\") -ieq $$d })) { [Environment]::SetEnvironmentVariable(\"Path\", (($$parts + $$d) -join \";\"), \"User\") }"'
  SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=5000
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  nsExec::ExecToLog 'powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden -Command "$$d = \"$INSTDIR\".TrimEnd(\"\\\"); $$p = [Environment]::GetEnvironmentVariable(\"Path\", \"User\"); if ($$p) { $$parts = @($$p -split \";\" | ForEach-Object { $$_.Trim() } | Where-Object { $$_ -ne \"\" -and $$_.TrimEnd(\"\\\") -ine $$d }); [Environment]::SetEnvironmentVariable(\"Path\", ($$parts -join \";\"), \"User\") }"'
  SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=5000
!macroend
