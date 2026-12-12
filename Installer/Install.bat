@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0\.."

set "PY_CMD="
where python >nul 2>&1 && set "PY_CMD=python"
if not defined PY_CMD (
    where py >nul 2>&1 && set "PY_CMD=py -3"
)
if not defined PY_CMD (
    echo ERROR: Python 3.10+ was not found on PATH.
    echo Install Python 3.12 from https://www.python.org/downloads/ or via:
    echo   winget install --id Python.Python.3.12 -e
    exit /b 1
)

%PY_CMD% -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
if errorlevel 1 (
    echo ERROR: WEPPCLIFF requires Python 3.10 or newer.
    %PY_CMD% --version
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment in .venv ...
    %PY_CMD% -m venv .venv
    if errorlevel 1 exit /b 1
)

set "VENV_PY=.venv\Scripts\python.exe"
set "REQ_FILE=requirements.txt"
if /i "%~1"=="--locked" set "REQ_FILE=requirements.lock"

if exist "wheelhouse" (
    echo Installing WEPPCLIFF offline from wheelhouse ...
    "%VENV_PY%" -m pip install --no-index --find-links wheelhouse -r "%REQ_FILE%"
    if errorlevel 1 exit /b 1
    "%VENV_PY%" -m pip install --no-index --find-links wheelhouse --no-deps -e .
    if errorlevel 1 exit /b 1
) else (
    "%VENV_PY%" -m pip install --upgrade pip
    if errorlevel 1 exit /b 1
    echo Installing WEPPCLIFF dependencies from %REQ_FILE% ...
    "%VENV_PY%" -m pip install -r "%REQ_FILE%"
    if errorlevel 1 exit /b 1
    "%VENV_PY%" -m pip install --no-deps -e .
    if errorlevel 1 exit /b 1
)

".venv\Scripts\weppcliff.exe" --version
if errorlevel 1 exit /b 1

echo.
echo WEPPCLIFF installation complete.
echo Run: .venv\Scripts\weppcliff.exe --help
endlocal
