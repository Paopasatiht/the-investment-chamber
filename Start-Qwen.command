#!/bin/zsh
set -eu
cd "${0:A:h}"
if [[ ! -x .venv/bin/python || ! -x .venv-mlx/bin/python ]]; then
  echo "Install both Python environments first. See README.md."
  exit 1
fi
exec .venv/bin/python scripts/start_local.py
