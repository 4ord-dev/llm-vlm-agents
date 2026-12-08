#!/usr/bin/env bash
# Start Agentic from this folder. Works on macOS and Linux.
set -euo pipefail

cd "$(dirname "$0")"

if command -v uv >/dev/null 2>&1; then
  UV=uv
elif [[ -x "${HOME}/.local/bin/uv" ]]; then
  UV="${HOME}/.local/bin/uv"
elif [[ -x /opt/homebrew/bin/uv ]]; then
  UV=/opt/homebrew/bin/uv
elif [[ -x /usr/local/bin/uv ]]; then
  UV=/usr/local/bin/uv
else
  echo "Install uv first: https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi

# Glass, keychain and the device extras are installed on every start.
exec "${UV}" run --extra devices --extra ports --extra bluetooth python -m agent_project "$@"
