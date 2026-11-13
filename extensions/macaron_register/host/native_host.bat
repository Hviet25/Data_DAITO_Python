@echo off
rem Started by Chrome (native messaging) - do not run by hand, do not print anything here.
set "PY=%~dp0..\..\..\myenv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" "%~dp0native_host.py" %*
