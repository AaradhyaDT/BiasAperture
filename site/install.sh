#!/usr/bin/env bash
set -euo pipefail

MODE="${BIAS_APERTURE_MODE:-}"
REF="${BIAS_APERTURE_REF:-main}"
# Public mirror: the installer does not sign in, so a private repository returns 404.
REPO_URL="https://github.com/AaradhyaDT/BiasAperture"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --core)
      MODE="core"
      shift
      ;;
    --direct|--all)
      MODE="direct"
      shift
      ;;
    --ref)
      if [[ $# -lt 2 ]]; then
        echo "[ERROR] --ref requires a branch or ref argument." >&2
        exit 2
      fi
      REF="$2"
      shift 2
      ;;
    -h|--help)
      cat <<'EOF'
BiasAperture Remote Installer (macOS / Linux)

Usage:
  curl -LsSf <portal-url>/install.sh | bash
  curl -LsSf <portal-url>/install.sh | BIAS_APERTURE_MODE=direct bash
  curl -LsSf <portal-url>/install.sh | bash -s -- --direct --ref main

Options:
  --core        Lightweight Core + Fairness backends (CSV & Audit Studio)
  --direct      Core + Fairness + PyTorch/Transformers/Visual XAI
  --ref <ref>   Git branch or ref name (default: main)
  -h, --help    Show this help message

With no mode given, an existing Direct Model install stays Direct Model.
EOF
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

MODE="$(printf '%s' "$MODE" | tr '[:upper:]' '[:lower:]')"
if [[ -n "$MODE" && "$MODE" != "core" && "$MODE" != "direct" ]]; then
  echo "[ERROR] Invalid mode '$MODE'. Expected 'core' or 'direct'." >&2
  exit 2
fi

if [[ "$REF" == refs/* ]]; then
  ARCHIVE_URL="${REPO_URL}/archive/${REF}.zip"
else
  HEAD_URL="${REPO_URL}/archive/refs/heads/${REF}.zip"
  TAG_URL="${REPO_URL}/archive/refs/tags/${REF}.zip"
  if command -v curl >/dev/null 2>&1; then
    if curl -fsSIL "${HEAD_URL}" >/dev/null 2>&1; then
      ARCHIVE_URL="${HEAD_URL}"
    elif curl -fsSIL "${TAG_URL}" >/dev/null 2>&1; then
      ARCHIVE_URL="${TAG_URL}"
    else
      echo "[ERROR] Could not download branch or tag '${REF}' from ${REPO_URL}. Check the name and your internet connection." >&2
      exit 1
    fi
  else
    ARCHIVE_URL="${HEAD_URL}"
  fi
fi

echo "=================================================================="
echo " BiasAperture Remote Installer ($(uname -s)) - Mode: ${MODE:-auto} (Ref: ${REF})"
echo "=================================================================="

export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
  echo "[*] uv not found. Installing Astral uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  if ! command -v uv >/dev/null 2>&1; then
    echo "[ERROR] uv installation completed, but 'uv' is not on PATH." >&2
    exit 1
  fi
else
  echo "[*] Found uv: $(command -v uv)"
fi

# uv replaces the whole tool environment, so carry an existing install's extras forward.
# shortcut: reads uv's receipt, not a public API; if its format changes we fall back to core.
if [[ -z "$MODE" ]]; then
  MODE="core"
  if grep -qE 'name = "bias-aperture", extras = \[[^]]*"(all|direct)"' \
    "$(uv tool dir --color never)/bias-aperture/uv-receipt.toml" 2>/dev/null; then
    MODE="direct"
    echo "[*] Keeping the Direct Model extras you already have. To remove them, re-run as: ... | BIAS_APERTURE_MODE=core bash"
  fi
fi

install_with_extras() {
  local extras="$1"
  local spec="bias_aperture[${extras}] @ ${ARCHIVE_URL}"
  echo "[*] Installing ${spec} ..."
  uv tool install --force --python ">=3.11" "${spec}"
}

if [[ "$MODE" == "direct" ]]; then
  if ! install_with_extras "all"; then
    echo "[ERROR] Direct installation (bias_aperture[all]) failed. Re-run with --core for CSV-only installation." >&2
    exit 1
  fi
else
  install_with_extras "fairness"
fi

echo "[*] Updating shell PATH configuration via 'uv tool update-shell'..."
uv tool update-shell >/dev/null 2>&1 || true
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

echo "[*] Verifying bias-aperture CLI..."
bias-aperture --help >/dev/null

echo ""
echo "[OK] BiasAperture installed cleanly."
echo "     Launch Audit Studio:  bias-aperture ui"
echo "     Run CLI audit:        bias-aperture --help"
