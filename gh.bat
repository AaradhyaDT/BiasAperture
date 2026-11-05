@echo off
setlocal
REM ============================================================================
REM gh.bat - Zero-Friction GitHub Workflow CLI Wrapper
REM Dispatches to github-workflow skill engine (gh.ps1) with UTF-8 hardening,
REM automated --body-file interception, task toggling, and branch governance.
REM ============================================================================

set "GLOBAL_PS1=%USERPROFILE%\.gemini\config\skills\github-workflow\scripts\gh.ps1"
set "TARGET_PS1=%GLOBAL_PS1%"

if exist "%~dp0scripts\gh.ps1" (
    set "TARGET_PS1=%~dp0scripts\gh.ps1"
) else if exist "%~dp0gh.ps1" (
    set "TARGET_PS1=%~dp0gh.ps1"
)

where pwsh >nul 2>nul
if %ERRORLEVEL% equ 0 (
    pwsh -NoProfile -ExecutionPolicy Bypass -File "%TARGET_PS1%" %*
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%TARGET_PS1%" %*
)
exit /b %ERRORLEVEL%
