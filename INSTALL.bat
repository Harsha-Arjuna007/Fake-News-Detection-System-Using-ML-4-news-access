@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0"
title The Bharat - One-Click Installer

set "LOG_FILE=%~dp0install_log.txt"
set "VENV_DIR=%~dp0.venv"
set "VENV_PY=%VENV_DIR%\Scripts\python.exe"
set "MARKER_FILE=%~dp0.installed_ok"

if exist "%MARKER_FILE%" del /f /q "%MARKER_FILE%" >nul 2>nul

echo ============================================================================ > "%LOG_FILE%"
echo   The Bharat - Installation Log (%DATE% %TIME%) >> "%LOG_FILE%"
echo ============================================================================ >> "%LOG_FILE%"

echo ============================================================================
echo   The Bharat - Fake News Detection System Using Machine Learning
echo   Automatic One-Click Windows Installer (Always Fetches Latest Python!)
echo ============================================================================
echo.
echo   Note: Windows XP is NOT supported by modern Python or ML libraries.
echo   Old Python versions are automatically removed AFTER the latest Python
echo   is installed and verified (Python Launcher is always kept).
echo.

rem ----------------------------------------------------------------------------
rem Step 1: Check Windows OS version (require Windows 10/11; reject legacy XP)
rem ----------------------------------------------------------------------------
echo [1/8] Checking Windows compatibility...
for /f "tokens=*" %%V in ('powershell -NoProfile -Command "[System.Environment]::OSVersion.Version.Major"') do set "WIN_MAJOR=%%V"
if not defined WIN_MAJOR set "WIN_MAJOR=0"
echo       Detected Windows Major Version: !WIN_MAJOR!
echo [INFO] Windows Major Version: !WIN_MAJOR! >> "%LOG_FILE%"
if !WIN_MAJOR! LSS 10 (
    echo [ERROR] Unsupported Windows version detected ^(Windows !WIN_MAJOR!^).
    echo         Modern Python and scikit-learn require Windows 10 or Windows 11.
    goto :fail
)

rem ----------------------------------------------------------------------------
rem Step 2: Check Internet Connectivity before checking/downloading Python
rem ----------------------------------------------------------------------------
echo.
echo [2/8] Checking internet connection...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; " ^
  "$ok = $false; " ^
  "foreach ($u in @('https://www.python.org/','https://pypi.org/simple/')) { " ^
  "  try { $r = Invoke-WebRequest -Uri $u -Method Head -TimeoutSec 8 -UseBasicParsing; if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 400) { $ok = $true; break } } catch {} " ^
  "} " ^
  "if (-not $ok) { exit 1 }"
if errorlevel 1 (
    echo [ERROR] No active internet connection detected.
    echo         Cannot reach https://www.python.org or https://pypi.org.
    echo         Please connect to the internet and double-click INSTALL.bat again.
    echo [ERROR] Internet connectivity check failed. >> "%LOG_FILE%"
    goto :fail
)
echo [OK] Internet connection verified.
echo [OK] Internet connectivity verified. >> "%LOG_FILE%"

rem ----------------------------------------------------------------------------
rem Step 3: Query python.org LIVE for today's latest stable Python version
rem         and compare against the highest installed Python on this PC
rem ----------------------------------------------------------------------------
set "ARCH_SUFFIX=amd64"
if /I "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "ARCH_SUFFIX=arm64"

echo.
echo [3/8] Checking python.org for today's latest stable Python version...
set "PY_TARGET_VER="
set "PY_URL="
set "TARGET_DIR="
for /f "usebackq tokens=1,2,3,4 delims=|" %%A in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0get_latest_python.ps1" -Arch %ARCH_SUFFIX%`) do (
    if /I "%%A"=="OK" (
        set "PY_TARGET_VER=%%B"
        set "PY_URL=%%C"
        set "TARGET_DIR=%%D"
    )
)
if not defined PY_TARGET_VER (
    echo [ERROR] Could not determine latest Python release from python.org.
    echo [ERROR] get_latest_python.ps1 failed. >> "%LOG_FILE%"
    goto :fail
)
echo [INFO] Latest official stable Python today: !PY_TARGET_VER!
echo [INFO] Latest stable Python on python.org: !PY_TARGET_VER! ^(!PY_URL!^) >> "%LOG_FILE%"

call :find_compatible_python
if defined PYTHON_EXE goto :check_installed_version
if defined FOUND_OLD (
    echo [INFO] Found older Python !FOUND_OLD!. Existing Python will NOT be uninstalled.
) else (
    echo [INFO] No Python 3.10+ found on this laptop.
)
echo [INFO] Downloading latest official Python !PY_TARGET_VER! from python.org...
goto :download_python

:check_installed_version
echo [INFO] Highest Python currently installed: !PY_VER_STR! ^("!PYTHON_EXE!"^)
if "!PY_VER_STR!"=="!PY_TARGET_VER!" goto :already_latest
powershell -NoProfile -Command "try { $i=[version]'!PY_VER_STR!'; $t=[version]'!PY_TARGET_VER!'; if ($i -ge $t) { exit 0 } else { exit 1 } } catch { exit 1 }"
if not errorlevel 1 goto :already_latest
echo [INFO] Newer Python !PY_TARGET_VER! is available ^(installed: !PY_VER_STR!^).
echo [INFO] Installing !PY_TARGET_VER! first, then automatically removing old !PY_VER_STR!...
echo [INFO] Upgrading from !PY_VER_STR! to !PY_TARGET_VER! with old-version cleanup. >> "%LOG_FILE%"
goto :download_python

:already_latest
echo [OK] Already up to date with latest Python !PY_VER_STR!. Skipping download.
echo [OK] Already on latest Python !PY_VER_STR! at !PYTHON_EXE! >> "%LOG_FILE%"
echo [INFO] Checking for old Python versions to remove...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0cleanup_old_python.ps1" -KeepVersion !PY_VER_STR!
goto :create_venv

:download_python

rem ----------------------------------------------------------------------------
rem Step 4: Download, verify signature & install latest Python to C: drive
rem ----------------------------------------------------------------------------
set "PY_INSTALLER=%TEMP%\python-!PY_TARGET_VER!-%ARCH_SUFFIX%.exe"

echo.
echo [4/8] Downloading official Python !PY_TARGET_VER! ^(%ARCH_SUFFIX%^)...
echo       Source: !PY_URL!
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; " ^
  "try { " ^
  "  Invoke-WebRequest -Uri '!PY_URL!' -OutFile '!PY_INSTALLER!' -UseBasicParsing; " ^
  "  $fi = Get-Item '!PY_INSTALLER!'; " ^
  "  if ($fi.Length -lt 15000000) { throw 'Downloaded file is unexpectedly small.' } " ^
  "  $sig = Get-AuthenticodeSignature '!PY_INSTALLER!'; " ^
  "  if ($sig.Status -ne 'Valid') { throw ('Invalid installer signature: ' + $sig.Status) } " ^
  "  Write-Host ('[OK] Verified installer signature: ' + $sig.SignerCertificate.Subject); " ^
  "} catch { Write-Error $_.Exception.Message; exit 1 }"
if errorlevel 1 (
    echo [ERROR] Failed to download or verify the official Python installer from python.org.
    echo         Check your internet connection, antivirus, or download manually from:
    echo         https://www.python.org/downloads/windows/
    echo [ERROR] Python download/signature verification failed. >> "%LOG_FILE%"
    goto :fail
)

echo [INFO] Installing Python !PY_TARGET_VER! automatically to !TARGET_DIR! ^(C: drive^)...
echo        - Install location: !TARGET_DIR!
echo        - Use admin privileges when installing py.exe: ENABLED ^(InstallLauncherAllUsers=1^)
echo        - Add python.exe to PATH: ENABLED ^(PrependPath=1^)
echo        - Approve the Windows UAC prompt ^(click Yes^) if it appears.
echo [INFO] Installing Python !PY_TARGET_VER! to !TARGET_DIR! with InstallAllUsers=1 InstallLauncherAllUsers=1 PrependPath=1 >> "%LOG_FILE%"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$installer = '!PY_INSTALLER!'; " ^
  "$argsList = @('/passive','InstallAllUsers=1','InstallLauncherAllUsers=1','PrependPath=1','Include_launcher=1','Include_pip=1','Include_test=0','TargetDir=!TARGET_DIR!'); " ^
  "try { " ^
  "  $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator); " ^
  "  if ($isAdmin) { " ^
  "    $p = Start-Process -FilePath $installer -ArgumentList $argsList -Wait -PassThru; " ^
  "  } else { " ^
  "    $p = Start-Process -FilePath $installer -ArgumentList $argsList -Verb RunAs -Wait -PassThru; " ^
  "  } " ^
  "  if (-not $p) { exit 1 } " ^
  "  exit $p.ExitCode; " ^
  "} catch { Write-Error $_.Exception.Message; exit 1 }"
if errorlevel 1 (
    echo [ERROR] Python installer failed or the Windows admin ^(UAC^) prompt was cancelled.
    echo [ERROR] Python installer failed or UAC cancelled. >> "%LOG_FILE%"
    goto :fail
)
del /f /q "!PY_INSTALLER!" >nul 2>nul

rem Re-detect newly installed latest Python directly
call :find_compatible_python
if not defined PYTHON_EXE (
    echo [ERROR] Python installation finished, but the executable could not be located.
    echo         Try restarting your computer and running INSTALL.bat again.
    echo [ERROR] Fresh Python executable not found after install. >> "%LOG_FILE%"
    goto :fail
)
echo [OK] Python !PY_VER_STR! installed successfully: "!PYTHON_EXE!"
echo [OK] Installed Python !PY_VER_STR! at !PYTHON_EXE! >> "%LOG_FILE%"

echo.
echo [INFO] Cleaning up old Python versions to save disk space...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0cleanup_old_python.ps1" -KeepVersion !PY_VER_STR!

rem ----------------------------------------------------------------------------
rem Step 5: Ensure Python & Scripts are on PATH, then create/upgrade .venv
rem ----------------------------------------------------------------------------
:create_venv
echo.
echo [5/8] Verifying PATH entry and preparing project virtual environment ^(.venv^)...
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$pyDir = Split-Path -Parent '!PYTHON_EXE!'; " ^
  "$scrDir = Join-Path $pyDir 'Scripts'; " ^
  "$curPath = [Environment]::GetEnvironmentVariable('Path', 'User'); if (-not $curPath) { $curPath = '' }; " ^
  "$parts = $curPath -split ';' | Where-Object { $_ }; " ^
  "$changed = $false; " ^
  "foreach ($d in @($pyDir, $scrDir)) { " ^
  "  if ((Test-Path -LiteralPath $d) -and ($parts -notcontains $d) -and ($env:Path -split ';' -notcontains $d)) { " ^
  "    $parts = @($d) + $parts; $changed = $true; " ^
  "  } " ^
  "} " ^
  "if ($changed) { [Environment]::SetEnvironmentVariable('Path', ($parts -join ';'), 'User'); Write-Host ('[OK] Added to User PATH: ' + $pyDir) } else { Write-Host '[OK] Python is already configured on PATH.' }"

if exist "%VENV_PY%" (
    for /f "usebackq tokens=*" %%W in (`powershell -NoProfile -Command "$v = & '%VENV_PY%' -c 'import sys; print(sys.version.split()[0])' 2>$null; if ($LASTEXITCODE -ne 0) { 'BROKEN' } else { $v.Trim() }"`) do set "VENV_VER=%%W"
    if /I "!VENV_VER!"=="BROKEN" (
        echo [INFO] Existing virtual environment is broken. Recreating .venv...
        rmdir /s /q "%VENV_DIR%"
    ) else if not "!VENV_VER!"=="!PY_VER_STR!" (
        echo [INFO] Upgrading .venv from Python !VENV_VER! to latest Python !PY_VER_STR!...
        rmdir /s /q "%VENV_DIR%"
    )
)
if not exist "%VENV_PY%" (
    "!PYTHON_EXE!" -m venv "%VENV_DIR%" >> "%LOG_FILE%" 2>&1
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment at "%VENV_DIR%".
        echo         Check install_log.txt for details.
        goto :fail
    )
)
echo [OK] Virtual environment ready ^(Python !PY_VER_STR!^).

rem ----------------------------------------------------------------------------
rem Step 6: Install/upgrade required Python libraries from requirements.txt
rem ----------------------------------------------------------------------------
echo.
echo [6/8] Upgrading pip and installing required libraries from requirements.txt...
echo       ^(This may take 2-5 minutes depending on internet speed.^)
"%VENV_PY%" -m pip install --upgrade pip setuptools wheel >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [WARN] Could not upgrade pip/setuptools/wheel. Continuing with existing pip...
)

"%VENV_PY%" -m pip install --prefer-binary -r "%~dp0requirements.txt" >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Installing libraries from requirements.txt failed on Python !PY_VER_STR!.
    echo         If a brand-new Python release just came out before prebuilt wheels
    echo         were uploaded to PyPI, check install_log.txt for the exact package.
    goto :fail
)
echo [OK] All required Python packages installed.

rem ----------------------------------------------------------------------------
rem Step 7: Configure .env, download NLP resources, and initialize SQLite DB
rem ----------------------------------------------------------------------------
echo.
echo [7/8] Configuring environment, NLP resources, and database...
"%VENV_PY%" "%~dp0setup_check.py" --generate-env >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Failed to create .env configuration file.
    goto :fail
)
echo [OK] Environment configuration ^(.env^) ready.

"%VENV_PY%" "%~dp0setup_check.py" --install-nlp >> "%LOG_FILE%" 2>&1
echo [OK] NLP resources checked/installed ^(see install_log.txt for details^).

"%VENV_PY%" "%~dp0setup_check.py" --init-db >> "%LOG_FILE%" 2>&1
if errorlevel 1 (
    echo [ERROR] Failed to initialize SQLite database. Check install_log.txt.
    goto :fail
)
echo [OK] SQLite database and RSS feed registry initialized.

rem ----------------------------------------------------------------------------
rem Step 8: Run full automated verification before claiming success
rem ----------------------------------------------------------------------------
echo.
echo [8/8] Verifying complete installation...
"%VENV_PY%" "%~dp0setup_check.py" --verify-all
set "VERIFY_RC=%ERRORLEVEL%"
"%VENV_PY%" "%~dp0setup_check.py" --verify-all >> "%LOG_FILE%" 2>&1
if not "%VERIFY_RC%"=="0" (
    echo [ERROR] Post-installation verification failed. See install_log.txt for details.
    goto :fail
)

echo %DATE% %TIME% > "%MARKER_FILE%"
echo.
echo ============================================================================
echo   INSTALLATION COMPLETED SUCCESSFULLY! ^(Python !PY_VER_STR!^)
echo ============================================================================
echo.
echo   To start the website anytime:
echo       Double-click RUN.bat
echo.
echo   Website URL:     http://127.0.0.1:5000
echo   Admin Dashboard: http://127.0.0.1:5000/admin
echo   Install Log:     install_log.txt
echo.
pause
exit /b 0

rem ============================================================================
rem Helper Subroutine: PowerShell-based highest Python 3.10+ discovery
rem ============================================================================
:find_compatible_python
set "PYTHON_EXE="
set "PY_VER_STR="
set "FOUND_OLD="

for /f "usebackq tokens=1,2,* delims=|" %%A in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0find_python.ps1"`) do (
    if /I "%%A"=="OK" (
        set "PY_VER_STR=%%B"
        set "PYTHON_EXE=%%C"
    ) else if /I "%%A"=="OLD" (
        set "FOUND_OLD=%%B"
    )
)
exit /b 0

:fail
echo.
echo ============================================================================
echo   INSTALLATION FAILED - Please review the error above and install_log.txt
echo ============================================================================
echo.
pause
exit /b 1
