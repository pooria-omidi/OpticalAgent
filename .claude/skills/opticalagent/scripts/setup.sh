#!/bin/bash
# Install OpticalAgent from this checkout with pinned dependencies. Safe to run again.
#   setup.sh            install, then the quick verification
#   setup.sh --install  install only
# The environment is .venv next to the checkout; OPTICALAGENT_VENV chooses another folder.
set -euo pipefail
skill=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
repo=$(cd "$skill/../../.." && pwd)
venv=${OPTICALAGENT_VENV:-$(dirname "$repo")/.venv}

if [ ! -x "$venv/bin/python" ]; then
  py=$(command -v python3.12) || { echo "setup: Python 3.12 is required (the pinned versions are tested with it)" >&2; exit 1; }
  "$py" -m venv "$venv"
fi

# Build from a copy of the package files only, so the checkout stays clean and project data are never copied.
src=$(mktemp -d)
trap 'rm -rf "$src"' EXIT
mkdir -p "$src/packages"
cp -r "$repo"/{pyproject.toml,PYPI.md,LICENSE,MANIFEST.in,src} "$src/"
cp -r "$repo/packages/opticalagent-core" "$src/packages/"

"$venv/bin/python" -m pip install -q --disable-pip-version-check -c "$skill/constraints.txt" \
  "$src/packages/opticalagent-core" "$src[cad,scipy]"
"$venv/bin/python" -m pip check
echo "Installed in $venv"
[ "${1:-}" = "--install" ] || "$venv/bin/python" "$skill/scripts/verify.py"
