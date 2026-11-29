#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

INSTALL_FLAG="--core"
for arg in "$@"; do
  case "$arg" in
    --direct|--all) INSTALL_FLAG="--direct" ;;
    --dev) INSTALL_FLAG="--dev" ;;
  esac
done

if [[ ! -x ".venv/bin/python" ]]; then
  echo "[*] First-time setup detected. Installing BiasAperture ($INSTALL_FLAG)..."
  bash "$SCRIPT_DIR/install.sh" "$INSTALL_FLAG"
fi

if command -v uv >/dev/null 2>&1; then
  exec uv run bias-aperture ui
fi

exec ".venv/bin/python" -m bias_aperture.cli ui
