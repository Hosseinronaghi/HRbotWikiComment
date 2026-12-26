#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME/HRbotWikiComment"
case "${1:-}" in
  preview) flags=(--once) ;;
  publish) flags=(--once --publish-and-move) ;;
  *) echo "Use preview or publish" >&2; exit 2 ;;
esac
.venv/bin/python -W error -m unittest discover -s tests
exec .venv/bin/python -u toolforge_cycle.py "${flags[@]}"
