@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

REM Optional manual override (edit as needed)
set "PYTHON_BIN_OVERRIDE=D:\Anaconda\python.exe"
set "CONDA_EXE_OVERRIDE="
set "CONDA_ENV_NAME=base"

set "PYTHON_BIN="
set "PYTHON_MODE=bin"
set "CONDA_CMD="

if defined PYTHON_BIN_OVERRIDE (
    if exist "%PYTHON_BIN_OVERRIDE%" (
        set "PYTHON_BIN=%PYTHON_BIN_OVERRIDE%"
        goto :PYTHON_READY
    )
)

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_BIN=.venv\Scripts\python.exe"
    goto :PYTHON_READY
)

if defined CONDA_PREFIX (
    if exist "%CONDA_PREFIX%\python.exe" (
        set "PYTHON_BIN=%CONDA_PREFIX%\python.exe"
        goto :PYTHON_READY
    )
)

where py >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_MODE=pylauncher"
    goto :PYTHON_READY
)

where python >nul 2>nul
if not errorlevel 1 (
    set "PYTHON_BIN=python"
    goto :PYTHON_READY
)

if exist "%USERPROFILE%\anaconda3\python.exe" (
    set "PYTHON_BIN=%USERPROFILE%\anaconda3\python.exe"
    goto :PYTHON_READY
)

if exist "%USERPROFILE%\miniconda3\python.exe" (
    set "PYTHON_BIN=%USERPROFILE%\miniconda3\python.exe"
    goto :PYTHON_READY
)

if exist "C:\ProgramData\Anaconda3\python.exe" (
    set "PYTHON_BIN=C:\ProgramData\Anaconda3\python.exe"
    goto :PYTHON_READY
)

if exist "C:\ProgramData\Miniconda3\python.exe" (
    set "PYTHON_BIN=C:\ProgramData\Miniconda3\python.exe"
    goto :PYTHON_READY
)

if exist "%LOCALAPPDATA%\anaconda3\python.exe" (
    set "PYTHON_BIN=%LOCALAPPDATA%\anaconda3\python.exe"
    goto :PYTHON_READY
)

if exist "%LOCALAPPDATA%\miniconda3\python.exe" (
    set "PYTHON_BIN=%LOCALAPPDATA%\miniconda3\python.exe"
    goto :PYTHON_READY
)

if defined CONDA_EXE_OVERRIDE (
    if exist "%CONDA_EXE_OVERRIDE%" (
        set "CONDA_CMD=%CONDA_EXE_OVERRIDE%"
        set "PYTHON_MODE=condarun"
        goto :PYTHON_READY
    )
)

for /f "delims=" %%I in ('where conda 2^>nul') do (
    set "CONDA_CMD=%%I"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

if exist "%USERPROFILE%\anaconda3\Scripts\conda.exe" (
    set "CONDA_CMD=%USERPROFILE%\anaconda3\Scripts\conda.exe"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

if exist "%USERPROFILE%\miniconda3\Scripts\conda.exe" (
    set "CONDA_CMD=%USERPROFILE%\miniconda3\Scripts\conda.exe"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

if exist "C:\ProgramData\Anaconda3\Scripts\conda.exe" (
    set "CONDA_CMD=C:\ProgramData\Anaconda3\Scripts\conda.exe"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

if exist "C:\ProgramData\Miniconda3\Scripts\conda.exe" (
    set "CONDA_CMD=C:\ProgramData\Miniconda3\Scripts\conda.exe"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

if exist "%LOCALAPPDATA%\anaconda3\Scripts\conda.exe" (
    set "CONDA_CMD=%LOCALAPPDATA%\anaconda3\Scripts\conda.exe"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

if exist "%LOCALAPPDATA%\miniconda3\Scripts\conda.exe" (
    set "CONDA_CMD=%LOCALAPPDATA%\miniconda3\Scripts\conda.exe"
    set "PYTHON_MODE=condarun"
    goto :PYTHON_READY
)

echo [ERROR] No Python interpreter found.
echo [HINT] 1. Install Python and add python.exe to PATH
echo [HINT] 2. Activate Conda environment and retry
echo [HINT] 3. Set PYTHON_BIN_OVERRIDE in this .bat file
echo [HINT] 4. Create .venv in project root and retry
pause
exit /b 1

:PYTHON_READY

REM FLASK_DEBUG=false here; config.py still loads .env from project root
set "FLASK_DEBUG=false"

echo ========================================
echo   Data Detection - Dev Mode
echo ========================================
echo.
echo URL: http://localhost:16897
echo Press Ctrl+C to stop
echo ========================================
echo.

if /i "%PYTHON_MODE%"=="pylauncher" (
    py -3 run_app.py
) else (
    if /i "%PYTHON_MODE%"=="condarun" (
        call "%CONDA_CMD%" run -n %CONDA_ENV_NAME% python run_app.py
    ) else (
        "%PYTHON_BIN%" run_app.py
    )
)

pause
endlocal
