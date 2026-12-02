@echo off
setlocal

if "%~1"=="" goto help
if /i "%~1"=="help" goto help

set "TARGET=%~1"
shift

if /i "%TARGET%"=="test" goto do_test
if /i "%TARGET%"=="test-serial" goto do_test_serial
if /i "%TARGET%"=="test-parallel" goto do_test_parallel
if /i "%TARGET%"=="lint" goto do_lint
if /i "%TARGET%"=="format" goto do_format
if /i "%TARGET%"=="verify" goto do_verify
if /i "%TARGET%"=="ci" goto do_ci
if /i "%TARGET%"=="ci-disable" goto do_ci_disable
if /i "%TARGET%"=="ci-enable" goto do_ci_enable
if /i "%TARGET%"=="audit" goto do_audit
if /i "%TARGET%"=="pdf" goto do_pdf
if /i "%TARGET%"=="reconcile" goto do_reconcile
if /i "%TARGET%"=="check-reports" goto do_check_reports
if /i "%TARGET%"=="ui" goto do_ui
if /i "%TARGET%"=="ui-static" goto do_ui_static
if /i "%TARGET%"=="sync" goto do_sync
if /i "%TARGET%"=="install" goto do_install
if /i "%TARGET%"=="install-direct" goto do_install_direct
if /i "%TARGET%"=="clean" goto do_clean

echo Unknown target: %TARGET%
echo Run 'make help' for available targets.
exit /b 1

:do_test
uv run --extra dev pytest %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_test_serial
uv run --extra dev pytest --serial %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_test_parallel
uv run --extra dev pytest -n auto --dist loadfile %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_lint
uv run --extra dev ruff check src/ %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_format
uv run --extra dev ruff format src/ %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_verify
uv run --extra dev python scripts\verify.py %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_ci
echo [####............] 25%% [1/4] Ruff format check
uv run --extra dev ruff format --check --diff src/
if errorlevel 1 exit /b %ERRORLEVEL%
echo [########........] 50%% [2/4] Ruff lint check
uv run --extra dev ruff check src/
if errorlevel 1 exit /b %ERRORLEVEL%
echo [############....] 75%% [3/4] Deterministic verification (scripts/verify.py)
uv run --extra dev python scripts\verify.py
if errorlevel 1 exit /b %ERRORLEVEL%
echo [################] 100%% [4/4] Full pytest suite (-v)
uv run --extra dev pytest -v --tb=short %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_ci_disable
for %%W in (ci.yml pr-title.yml audit-trail-linker.yml sync-drive.yml) do gh workflow disable %%W
exit /b %ERRORLEVEL%

:do_ci_enable
for %%W in (ci.yml pr-title.yml audit-trail-linker.yml sync-drive.yml) do gh workflow enable %%W
exit /b %ERRORLEVEL%

:do_audit
uv run --extra dev python scripts\build_reference_audit.py --predictions-file docs/research/reference_audit_records.csv --output-dir docs/research
if errorlevel 1 exit /b %ERRORLEVEL%
uv run --extra dev python scripts\render_reference_report.py %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_pdf
uv run --extra dev python scripts\export_report_pdf.py report\audit_report_val_resnet_race.html report\audit_report_val_resnet_race.pdf %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_reconcile
uv run --extra dev python scripts\reconcile_reports.py --heal %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_check_reports
uv run --extra dev python scripts\reconcile_reports.py --check %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_ui
uv run --extra dev python -m bias_aperture.cli ui %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_ui_static
uv run --extra dev python -m bias_aperture.cli ui --export-static BiasAperture_Audit_Studio.html %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_sync
call "%~dp0scripts\sync.bat" %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_install
uv sync --extra fairness %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_install_direct
uv sync --extra fairness --extra direct %1 %2 %3 %4 %5 %6 %7 %8 %9
exit /b %ERRORLEVEL%

:do_clean
python -c "import shutil, pathlib; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').rglob('__pycache__')]; [shutil.rmtree(p, ignore_errors=True) for p in pathlib.Path('.').glob('.*_cache')]"
exit /b 0

:help
echo BiasAperture — Engineering ^& Build Automation
echo.
echo Usage:
echo   make test          Run full test suite [serial default]
echo   make test-serial   Run full test suite serially in a single process [--serial]
echo   make test-parallel Run full test suite concurrently via pytest-xdist [--parallel]
echo   make lint          Run ruff linter check
echo   make format        Run ruff code formatter
echo   make verify        Run deterministic verification suite [AST, lint, SHA, report integrity]
echo   make ci            Run full local CI pipeline [format check, lint, verify, pytest]
echo   make ci-disable    Disable GitHub Actions workflows on origin
echo   make ci-enable     Re-enable GitHub Actions workflows on origin
echo   make audit         Run CLI audit pipeline on sample predictions
echo   make pdf           Export HTML compliance report to A4 PDF
echo   make reconcile     Self-heal and regenerate all HTML reports and companion PDFs
echo   make check-reports Audit reports against offline contract and consistency
echo   make ui            Launch interactive Audit Studio GUI
echo   make ui-static     Build standalone zero-Python BiasAperture_Audit_Studio.html
echo   make sync          Synchronize across remotes [compulsory: origin, duo; optional: org]
echo   make install        Install project and core/fairness dependencies via uv
echo   make install-direct Install core, fairness, PyTorch, and Visual XAI dependencies via uv
echo   make clean          Remove bytecode, pytest, and ruff cache artifacts
exit /b 0
