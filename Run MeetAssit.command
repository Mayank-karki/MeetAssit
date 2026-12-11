#!/bin/zsh
set -e
cd -- "${0:A:h}"
if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python start.py
fi
echo 'Install the project dependencies using the macOS instructions in README.md.'
exit 1
