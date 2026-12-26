@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo DormMonitor - Phase 0 Microphone Diagnostic
echo ==========================================
echo.

py -3.14 --version >nul 2>&1
if errorlevel 1 (
    echo Python 3.14 was not found through the Windows Python launcher.
    echo Please confirm that Python 3.14.8 is installed and the "py" launcher works.
    echo.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating an isolated project environment...
    py -3.14 -m venv .venv
    if errorlevel 1 (
        echo Failed to create the virtual environment.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import sounddevice, webrtcvad, numpy; from ai_edge_litert.interpreter import Interpreter" >nul 2>&1
if errorlevel 1 (
    echo Installing audio and machine-learning dependencies...
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Dependency installation failed. Check your internet connection and try again.
        pause
        exit /b 1
    )
)

echo Preparing the local YAMNet sound classifier...
".venv\Scripts\python.exe" tools\setup_yamnet.py
if errorlevel 1 (
    echo YAMNet is unavailable. The acoustic monitor will still start.
)

echo Starting DormMonitor...
".venv\Scripts\python.exe" tools\phase0_diagnostic.py
if errorlevel 1 (
    echo.
    echo DormMonitor exited with an error.
    pause
)
endlocal
