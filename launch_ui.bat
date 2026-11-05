@echo off
setlocal
REM ============================================================================
REM BiasAperture Interactive Audit Studio Launcher (Windows)
REM Zero-friction double-click launcher for non-technical reviewers and engineers.
REM Automatically resolves Python/uv; falls back cleanly to standalone browser mode.
REM ============================================================================

cd /d "%~dp0"

set "PYTHON_EXE="
if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else (
    where uv >nul 2>nul
    if %ERRORLEVEL% equ 0 (
        echo [BiasAperture] Launching interactive Audit Studio server via uv...
        uv run --extra dev python -m bias_aperture.cli ui %*
        goto done
    )
    where python >nul 2>nul
    if %ERRORLEVEL% equ 0 (
        set "PYTHON_EXE=python"
    )
)

if defined PYTHON_EXE (
    echo [BiasAperture] Starting local Audit Studio server on http://127.0.0.1:8501...
    set "PYTHONPATH=src;%PYTHONPATH%"
    "%PYTHON_EXE%" -m bias_aperture.cli ui %*
    goto done
)

REM ── Zero-Python Fallback ──
echo [BiasAperture] Python was not detected on this system.
echo [BiasAperture] Opening standalone zero-Python Audit Studio in your default web browser...

if not exist "BiasAperture_Audit_Studio.html" (
    echo [Error] BiasAperture_Audit_Studio.html not found in current directory.
    pause
    exit /b 1
)

start "" "%~dp0BiasAperture_Audit_Studio.html"

:done
exit /b %ERRORLEVEL%
