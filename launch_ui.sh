#!/usr/bin/env sh
# ==============================================================================
# BiasAperture Interactive Audit Studio Launcher (Linux & POSIX)
# Executable shell launcher that starts local server or falls back to opening
# BiasAperture_Audit_Studio.html in default system browser.
# ==============================================================================

set -e
cd "$(dirname "$0")"

PYTHON_CMD=""
if [ -x ".venv/bin/python" ]; then
    PYTHON_CMD=".venv/bin/python"
elif command -v uv >/dev/null 2>&1; then
    echo "[BiasAperture] Launching interactive Audit Studio server via uv..."
    exec uv run --extra dev python -m bias_aperture.cli ui "$@"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_CMD="python3"
fi

if [ -n "$PYTHON_CMD" ]; then
    echo "[BiasAperture] Starting local Audit Studio server on http://127.0.0.1:8501..."
    export PYTHONPATH="src:${PYTHONPATH:-}"
    exec "$PYTHON_CMD" -m bias_aperture.cli ui "$@"
fi

# Zero-Python Fallback
echo "[BiasAperture] Python was not detected on this system."
echo "[BiasAperture] Opening standalone zero-Python Audit Studio in your default web browser..."
if [ -f "BiasAperture_Audit_Studio.html" ]; then
    if command -v xdg-open >/dev/null 2>&1; then
        xdg-open "./BiasAperture_Audit_Studio.html"
    elif command -v gio >/dev/null 2>&1; then
        gio open "./BiasAperture_Audit_Studio.html"
    elif command -v sensible-browser >/dev/null 2>&1; then
        sensible-browser "./BiasAperture_Audit_Studio.html"
    else
        echo "Please open ./BiasAperture_Audit_Studio.html in your web browser."
    fi
else
    echo "[Error] BiasAperture_Audit_Studio.html was not found."
    exit 1
fi
