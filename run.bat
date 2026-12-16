@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "VENV_PY=.venv\Scripts\python.exe"
set "STAMP=.venv\mailrelay-requirements.txt"
set "CHECK_VERSION=import sys; sys.exit(sys.version_info < (3, 11))"

if exist "%VENV_PY%" goto check
if defined PYTHON goto create
py -3 -c "%CHECK_VERSION%" 2>nul
if errorlevel 1 (
    set "PYTHON=python"
    goto create
)
py -3 -m venv .venv || exit /b 1
goto check

:create
"%PYTHON%" -c "%CHECK_VERSION%" || goto oldpython
"%PYTHON%" -m venv .venv || exit /b 1

:check
"%VENV_PY%" -c "%CHECK_VERSION%" || goto oldpython
if exist "%STAMP%" (
    fc /b requirements.txt "%STAMP%" >nul
    if not errorlevel 1 goto run
)
"%VENV_PY%" -m pip install --disable-pip-version-check -r requirements.txt || exit /b 1
copy /y requirements.txt "%STAMP%" >nul || exit /b 1

:run
"%VENV_PY%" main.py
exit /b %errorlevel%

:oldpython
echo Python 3.11+ required. Check the existing .venv or set PYTHON to a Python executable. 1>&2
exit /b 1
