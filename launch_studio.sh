#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

INSTALL_FLAG="--core"
EXPLICIT_MODE=0
UI_ARGS=()
for arg in "$@"; do
  case "$arg" in
    --core)
      INSTALL_FLAG="--core"
      EXPLICIT_MODE=1
      ;;
    --direct|--all)
      INSTALL_FLAG="--direct"
      EXPLICIT_MODE=1
      ;;
    --dev)
      INSTALL_FLAG="--dev"
      EXPLICIT_MODE=1
      ;;
    *)
      UI_ARGS+=("$arg")
      ;;
  esac
done

if [[ ! -x ".venv/bin/python" || "$EXPLICIT_MODE" -eq 1 ]]; then
  echo "[*] Ensuring BiasAperture environment ($INSTALL_FLAG)..."
  bash "$SCRIPT_DIR/install.sh" "$INSTALL_FLAG"
fi

if command -v uv >/dev/null 2>&1; then
  exec uv run --no-sync bias-aperture ui "${UI_ARGS[@]}"
fi

exec ".venv/bin/python" -m bias_aperture.cli ui "${UI_ARGS[@]}"
