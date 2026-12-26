#!/bin/bash
set -euo pipefail
cd "$HOME/HRbotWikiComment"
umask 077
.venv/bin/python -W error -m unittest discover -s tests
exec .venv/bin/python -u toolforge_cycle.py --publish-and-move --retry-failed
