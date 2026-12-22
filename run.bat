@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title The Bharat - Running Portal

set "VENV_DIR=%~dp0.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "VENV_ACTIVATE=%VENV_DIR%\Scripts\activate.bat"
set "MARKER_FILE=%~dp0.installed_ok"

echo ============================================================================
echo   The Bharat - Fake News Detection System Using Machine Learning
echo ============================================================================
echo.

rem 1. Verify installation is complete and works on THIS laptop (catches copied .venv folders!)
if not exist "%VENV_PY%" (
    echo [ERROR] Project virtual environment not found.
    echo         Please double-click INSTALL.bat first to complete automatic setup.
    echo.
    pause
    exit /b 1
)

"%VENV_PY%" -c "import flask, requests, bs4, feedparser, sklearn, pandas, numpy" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python environment is incomplete or was copied from another laptop.
    echo         Please double-click INSTALL.bat once to set up this laptop properly.
    echo.
    pause
    exit /b 1
)

rem 2. Activate virtual environment
call "%VENV_ACTIVATE%"
if errorlevel 1 (
    echo [ERROR] Failed to activate virtual environment. Re-run INSTALL.bat.
    pause
    exit /b 1
)

rem 3. Start web application & automatically open default browser once ready
echo [INFO] Starting The Bharat web server...
echo [INFO] Your default web browser will open automatically when ready.
echo [INFO] Keep this window open while using the website.
echo.

"%VENV_PY%" "%~dp0setup_check.py" --run-server
set "EXIT_CODE=%ERRORLEVEL%"

echo.
if not "%EXIT_CODE%"=="0" (
    echo [ERROR] The server stopped unexpectedly ^(exit code %EXIT_CODE%^).
    echo         Review any error messages above or re-run INSTALL.bat.
) else (
    echo [INFO] Server stopped cleanly.
)
pause
exit /b %EXIT_CODE%
