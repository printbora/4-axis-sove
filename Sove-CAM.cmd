@echo off
setlocal
cd /d "%~dp0"
set "PY=%~dp0..\.venv-sove\Scripts\python.exe"
if not exist "%PY%" (
  py -3 -m venv "%~dp0..\.venv-sove"
  if errorlevel 1 goto fail
)
"%PY%" -c "import numpy, PIL, shapely, tkinter; from shapely import orient_polygons" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install --disable-pip-version-check --only-binary=:all: --no-index --find-links "%~dp0..\Sove-Windows-Kurulum" -r sove\tek_kule\requirements-cam.txt
  if errorlevel 1 (
    "%PY%" -m pip install --disable-pip-version-check --only-binary=:all: -r sove\tek_kule\requirements-cam.txt
    if errorlevel 1 goto fail
  )
)
if /I "%~1"=="test" (
  "%PY%" -m unittest discover -s sove\tek_kule -p test_cam.py -v
  exit /b
)
if "%~1"=="" (
  "%PY%" sove\tek_kule\cam.py
) else (
  "%PY%" sove\tek_kule\cam.py "%~f1"
)
if not errorlevel 1 exit /b 0
:fail
echo Python 3.11+ ve CAM paketlerini kontrol edin.
pause
exit /b 1
