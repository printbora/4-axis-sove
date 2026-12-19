@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\.venv-sove\Scripts\python.exe"
if not exist "%PY%" (
  py -3 -m venv "%~dp0..\.venv-sove"
  if errorlevel 1 goto fail
)
"%PY%" -c "import serial, tkinter; assert serial.VERSION=='3.5'" 2>nul
if errorlevel 1 (
  if exist "%~dp0..\Sove-Windows-Kurulum\pyserial-3.5-py2.py3-none-any.whl" (
    "%PY%" -m pip install --no-index --find-links "%~dp0..\Sove-Windows-Kurulum" pyserial==3.5
  ) else (
    "%PY%" -m pip install pyserial==3.5
  )
  if errorlevel 1 goto fail
)
if /I "%~1"=="test" (
  "%PY%" -m unittest discover -s sove\tek_kule -v
  exit /b
)
"%PY%" sove\tek_kule\panel.py
if not errorlevel 1 exit /b 0
:fail
echo Python 3, Tk ve pySerial kurulumunu kontrol edin.
pause
exit /b 1
