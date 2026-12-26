#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME/HRbotWikiComment"
.venv/bin/python -W error -m unittest discover -s tests
.venv/bin/python -u panel_worker.py --check
exec .venv/bin/python -u panel_worker.py
