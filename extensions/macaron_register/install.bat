@echo off
rem Macaron Register - one-time setup (double-click). Afterwards just press
rem "Tao file template" in DAITO Tools - Chrome starts the Python part by itself.
rem   install.bat <extension-id>   add an ID by hand (the popup shows it if needed)
rem   install.bat --uninstall      remove
cd /d "%~dp0"
set "PY=%~dp0..\..\myenv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" host\install.py %*
echo.
echo Xong. Bam lai icon DAITO Tools - Macaron Register.
pause
