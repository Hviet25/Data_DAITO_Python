@echo off
setlocal
cd /d "%~dp0"
echo === DATA DAITO setup ===

rem The versions in requirements.txt only exist for 64-bit (x64) Python 3.12 - 3.14. 3.14 first: the tested one.
set "CHECK=import sys, sysconfig, tkinter, venv; sys.exit(not ((3, 12) <= sys.version_info[:2] <= (3, 14) and sysconfig.get_platform() == 'win-amd64'))"

rem Keep a working myenv. Rebuild it when its Python was removed, is the wrong version, or it came from another PC.
rem (No goto / labels in this file: they can fail when it is downloaded as a ZIP with LF line endings.)
set "PY="
"myenv\Scripts\python.exe" -c "%CHECK%" >nul 2>nul && set "PY=keep"
for %%P in ("py -3.14" "py -3.13" "py -3.12" "python") do if not defined PY (
  %%~P -c "%CHECK%" >nul 2>nul && set "PY=%%~P"
)
if not defined PY (
  echo [X] Python 3.14 ^(64-bit^) not found. Python 3.15, 3.11 and older, 32-bit and ARM versions do not work.
  echo     1. Install https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe
  echo        and tick "Add python.exe to PATH". Other Python versions can stay installed.
  echo     2. Run setup.bat again.
  pause
  exit /b 1
)

if not "%PY%"=="keep" (
  echo Creating virtual environment myenv with %PY% ...
  %PY% -m venv --clear myenv
  if errorlevel 1 (
    echo [X] Could not create myenv. Close DATA DAITO if it is open, then run setup.bat again.
    pause
    exit /b 1
  )
)

echo Installing libraries ...
"myenv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [X] pip install failed - see the error above. Usual causes: no internet, or DATA DAITO is still open.
  echo     Then run setup.bat again.
  pause
  exit /b 1
)

rem DAITO_DATA imports every tool; the others are libraries the tools only load when they are used.
"myenv\Scripts\python.exe" -c "import DAITO_DATA, cv2, onnxruntime, docx, reportlab, pymysql, cryptography, xlrd; print('[OK] Libraries and tools')"
if errorlevel 1 (
  echo [X] A library or tool does not load - see the error above.
  pause
  exit /b 1
)

rem Lets the DAITO Tools button "Macaron Register" start Python by itself (Chrome native messaging).
"myenv\Scripts\python.exe" extensions\macaron_register\host\install.py
if errorlevel 1 echo [!] Macaron Register was not set up - see the error above. The other tools work.

set "MISSING="
for %%F in (PP-OCRv6_det_small.onnx PP-OCRv6_rec_small.onnx) do if not exist "driver\ocr_models\%%F" set "MISSING=1"
if defined MISSING (
  echo [!] OCR models missing in driver\ocr_models - run "git pull" again.
) else (
  echo [OK] OCR models
)

echo.
echo Done. Start the app with run.bat
echo.
echo Chrome tools, first time only: open chrome://extensions, turn on Developer mode, click "Load unpacked" and choose
echo   %~dp0extensions\daito_tools
pause
