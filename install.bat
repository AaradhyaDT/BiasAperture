@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"

set "MODE=core"
:parse_args
if "%~1"=="" goto done_args
if /i "%~1"=="--core" set "MODE=core"
if /i "%~1"=="--direct" set "MODE=direct"
if /i "%~1"=="--all" set "MODE=direct"
if /i "%~1"=="--dev" set "MODE=dev"
if /i "%~1"=="--help" goto show_help
if /i "%~1"=="-h" goto show_help
shift
goto parse_args

:show_help
echo BiasAperture Windows Installer
echo.
echo Usage: install.bat [--core ^| --direct ^| --dev]
echo   --core    Lightweight core + fairness backends (CSV audit ^& Audit Studio)
echo   --direct  Core + fairness + PyTorch/Transformers/Visual XAI (1-click HF runs)
echo   --dev     Full development environment (direct + pytest + ruff)
exit /b 0

:done_args
echo ==================================================================
echo  BiasAperture Installer ^(Windows^) - Mode: %MODE%
echo ==================================================================

where uv >nul 2>&1
if %ERRORLEVEL%==0 (
    echo [*] Found uv package manager.
    if "%MODE%"=="dev" (
        uv sync --extra dev
    ) else if "%MODE%"=="direct" (
        uv sync --extra fairness --extra direct
    ) else (
        uv sync --extra fairness
    )
    if errorlevel 1 exit /b 1
    echo [*] Verifying CLI entrypoint...
    uv run bias-aperture --help >nul
    if errorlevel 1 exit /b 1
    echo [OK] Installed via uv. Run: uv run bias-aperture ui
    exit /b 0
)

echo [*] uv not found; falling back to Python .venv + pip...
set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3"
if not defined PY_CMD (
    where python >nul 2>&1 && set "PY_CMD=python"
)
if not defined PY_CMD (
    echo [ERROR] Python 3.11+ or uv is required. Install Python from https://www.python.org/ or uv from https://docs.astral.sh/uv/
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [*] Creating virtual environment in .venv...
    %PY_CMD% -m venv .venv
    if errorlevel 1 exit /b 1
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if "%MODE%"=="dev" (
    pip install -e ".[dev]"
) else if "%MODE%"=="direct" (
    pip install -e ".[all]"
) else (
    pip install -e ".[fairness]"
)
if errorlevel 1 exit /b 1

bias-aperture --help >nul
if errorlevel 1 exit /b 1

echo [OK] Installed into .venv. Launch Audit Studio with: launch_studio.bat
exit /b 0
