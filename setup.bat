@echo off
setlocal
cd /d "%~dp0"
echo === DATA DAITO setup ===

set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version >nul 2>nul
if errorlevel 1 (
  echo [X] Python not found. Install Python 3.11 or newer from https://www.python.org/downloads/
  echo     and tick "Add python.exe to PATH", then run setup.bat again.
  pause
  exit /b 1
)

if not exist "myenv\Scripts\python.exe" (
  echo Creating virtual environment myenv ...
  %PY% -m venv myenv
  if errorlevel 1 (
    echo [X] Could not create myenv.
    pause
    exit /b 1
  )
)

echo Installing libraries ...
"myenv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo [X] pip install failed - check the internet connection, then run setup.bat again.
  pause
  exit /b 1
)

"myenv\Scripts\python.exe" -c "import cv2, numpy, onnxruntime, docx, reportlab, customtkinter, PIL, pandas, openpyxl, requests, selenium, pymysql, tksheet, bs4; print('[OK] Libraries')"
if errorlevel 1 (
  echo [X] A library does not load - see the error above.
  pause
  exit /b 1
)

rem Lets the DAITO Tools button "Macaron Register" start Python by itself (Chrome native messaging).
"myenv\Scripts\python.exe" extensions\macaron_register\host\install.py

set "MISSING="
for %%F in (PP-OCRv6_det_small.onnx PP-OCRv6_rec_small.onnx) do if not exist "driver\ocr_models\%%F" set "MISSING=1"
if defined MISSING (
  echo [!] OCR models missing in driver\ocr_models - run "git pull" again.
) else (
  echo [OK] OCR models
)

echo.
echo Done. Start the app with run.bat
pause
