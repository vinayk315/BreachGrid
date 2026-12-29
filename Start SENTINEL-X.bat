@echo off
rem Only setup may read the keyboard, so every other step gets "<nul".
rem Prepares and starts SENTINEL-X on this computer. CI uses "prepare", which stops before starting,
rem and SENTINEL_SETUP_ARGS, which answers the setup questions.
setlocal
title SENTINEL-X
cd /d "%~dp0"
if not defined SENTINEL_PORT set "SENTINEL_PORT=8400"

where node >nul 2>nul || (echo Node.js is missing. Install it from https://nodejs.org and start again.& goto failed)

set "UV=uv"
where uv >nul 2>nul && goto have_uv
set "PY=py"
where py >nul 2>nul || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 12))" <nul >nul 2>nul || (echo Python 3.12 or newer is missing. Install it from https://www.python.org/downloads and start again.& goto failed)
%PY% -m uv --version <nul >nul 2>nul || %PY% -m pip install --quiet --user uv <nul || goto failed
set "UV=%PY% -m uv"
:have_uv

cd frontend
fc /b package-lock.json node_modules\.installed-lock >nul 2>nul && goto packages_ready
echo Installing the web app. This takes a minute or two the first time.
call npm ci --no-fund --no-audit <nul || goto failed
copy /y package-lock.json node_modules\.installed-lock >nul
:packages_ready
echo Building the web app.
call npm run --silent build <nul >"%TEMP%\sentinel-build.log" 2>&1 || (type "%TEMP%\sentinel-build.log"& goto failed)

cd ..\backend
echo Preparing the service.
%UV% sync --quiet --locked --no-dev <nul || goto failed
%UV% run --no-sync python -m sentinel setup %SENTINEL_SETUP_ARGS% || goto failed
if /i "%~1"=="prepare" exit /b 0

echo.
echo Opening http://localhost:%SENTINEL_PORT% in your browser. Keep this window open while you use SENTINEL-X.
start "" /b cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:%SENTINEL_PORT%"
%UV% run --no-sync python -m sentinel serve
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo SENTINEL-X did not start. The reason is shown above.
if /i not "%~1"=="prepare" pause
exit /b 1
