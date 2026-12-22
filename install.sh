#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

MODE="core"
KEEP="--inexact"  # only an explicit --core removes installed extras
for arg in "$@"; do
  case "$arg" in
    --core) MODE="core"; KEEP="" ;;
    --direct|--all) MODE="direct" ;;
    --dev) MODE="dev" ;;
    -h|--help)
      cat <<'EOF'
BiasAperture Installer (Linux / macOS)

Usage: ./install.sh [--core | --direct | --dev]
  --core    Lightweight core + fairness backends (CSV audit & Audit Studio);
            passing it removes other extras (uv only)
  --direct  Core + fairness + PyTorch/Transformers/Visual XAI (1-click HF runs)
  --dev     Full development environment (direct + pytest + ruff)
EOF
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

echo "=================================================================="
echo " BiasAperture Installer ($(uname -s)) - Mode: $MODE"
echo "=================================================================="

if command -v uv >/dev/null 2>&1; then
  echo "[*] Found uv package manager."
  case "$MODE" in
    dev) uv sync $KEEP --extra dev ;;
    direct) uv sync $KEEP --extra fairness --extra direct ;;
    *) uv sync $KEEP --extra fairness ;;
  esac
  echo "[*] Verifying CLI entrypoint..."
  uv run --no-sync bias-aperture --help >/dev/null
  echo "[OK] Installed via uv. Launch Audit Studio with: ./launch_studio.sh"
  exit 0
fi

echo "[*] uv not found; falling back to Python .venv + pip..."
PY_BIN=""
for candidate in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1; then
    if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
      PY_BIN="$candidate"
      break
    fi
  fi
done

if [[ -z "$PY_BIN" ]]; then
  echo "[ERROR] Python 3.11+ or uv is required." >&2
  exit 1
fi

if [[ ! -x ".venv/bin/python" ]]; then
  echo "[*] Creating virtual environment in .venv using $PY_BIN..."
  "$PY_BIN" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
case "$MODE" in
  dev) pip install -e ".[dev]" ;;
  direct) pip install -e ".[all]" ;;
  *) pip install -e ".[fairness]" ;;
esac

bias-aperture --help >/dev/null
echo "[OK] Installed into .venv. Launch Audit Studio with: ./launch_studio.sh"
