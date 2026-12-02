@echo off
setlocal
cd /d "%~dp0"

set "INSTALL_FLAG=--core"
set "EXPLICIT_MODE=0"
:parse_mode
if /i "%~1"=="--core" (set "INSTALL_FLAG=--core" & set "EXPLICIT_MODE=1" & shift & goto parse_mode)
if /i "%~1"=="--direct" (set "INSTALL_FLAG=--direct" & set "EXPLICIT_MODE=1" & shift & goto parse_mode)
if /i "%~1"=="--all" (set "INSTALL_FLAG=--direct" & set "EXPLICIT_MODE=1" & shift & goto parse_mode)
if /i "%~1"=="--dev" (set "INSTALL_FLAG=--dev" & set "EXPLICIT_MODE=1" & shift & goto parse_mode)

set "UI_ARGS="
:collect_args
if "%~1"=="" goto done_args
set "UI_ARGS=%UI_ARGS% %1"
shift
goto collect_args
:done_args

if not exist ".venv\Scripts\python.exe" (
    echo [*] First-time setup detected. Installing BiasAperture ^(%INSTALL_FLAG%^)...
    call "%~dp0install.bat" %INSTALL_FLAG%
    if errorlevel 1 exit /b 1
) else if "%EXPLICIT_MODE%"=="1" (
    echo [*] Updating BiasAperture environment ^(%INSTALL_FLAG%^)...
    call "%~dp0install.bat" %INSTALL_FLAG%
    if errorlevel 1 exit /b 1
)

where uv >nul 2>&1
if %ERRORLEVEL%==0 (
    uv run --no-sync bias-aperture ui%UI_ARGS%
    exit /b %ERRORLEVEL%
)

".venv\Scripts\python.exe" -m bias_aperture.cli ui%UI_ARGS%
exit /b %ERRORLEVEL%
