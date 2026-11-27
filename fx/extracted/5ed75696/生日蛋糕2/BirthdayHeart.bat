@echo off
rem ============================================================
rem  Birthday Heart launcher
rem  Double-click to run. Uses -ExecutionPolicy Bypass so the
rem  user never needs to change the system execution policy.
rem  -STA is required by WinForms. -WindowStyle Hidden hides
rem  the console window so only the popups are visible.
rem ============================================================
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0BirthdayHeart.ps1"
