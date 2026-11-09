@echo off
cd /d "%~dp0"
if not exist "myenv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
"myenv\Scripts\python.exe" DAITO_DATA.py
if errorlevel 1 pause
