#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME/HRbotWikiComment"
[[ "$1" =~ ^output/\.ready-[0-9]+-[0-9]+$ ]] || exit 1
.venv/bin/python -W error -m unittest discover -s tests
.venv/bin/python -u toolforge_cycle.py
printf 'ready\n' > "$1"
