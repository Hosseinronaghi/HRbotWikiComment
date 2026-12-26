#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  setup)
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python task4_runner.py
    ;;
  publish)
    exec .venv/bin/python -u task4_runner.py --publish
    ;;
  *)
    echo 'Choose setup (preview only) or publish' >&2
    exit 1
    ;;
esac
