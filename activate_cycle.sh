#!/bin/bash
# Run on the Toolforge bastion as tools.hrbot-wikicomment.
set -euo pipefail
cd "$HOME/HRbotWikiComment"
[[ "$(whoami)" == tools.hrbot-wikicomment ]] || exit 1
[[ -x .venv/bin/python && -f toolforge_cycle.py ]] || exit 1
jobs=$(toolforge jobs list)
echo "$jobs"
if grep -Eq '(^|[[:space:]+|])hrbot-cycle([[:space:]|]|$)' <<<"$jobs"; then
    echo "hrbot-cycle already exists. Check toolforge jobs show hrbot-cycle."
    exit 1
fi
if grep -E 'hrbot-(56-now|task4)' <<<"$jobs" | grep -Eiq 'running|starting'; then
    echo "Wait for the existing run to finish."
    exit 1
fi
# A fresh stamp is written only after tests, login and all three read-only plans.
stamp="output/.ready-$(date +%s)-$$"
check="hrbot-pre-$$"
toolforge jobs run "$check" --image python3.11 --mount all --filelog \
    --command "bash HRbotWikiComment/activate_cycle_check.sh $stamp" --wait 7200 || {
    tail -n 35 "$HOME/$check.err" || true
    exit 1
}
tail -n 20 "$HOME/$check.out" || true
if [[ ! -f "$stamp" || "$(cat "$stamp")" != "ready" ]]; then
    tail -n 35 "$HOME/$check.err" || true
    exit 1
fi
rm -f "$stamp"
# First slot at least five minutes from now. Daily ticks, alternate UTC days.
first=$(( ($(date -u +%s) / 60 + 6) * 60 ))
anchor=$((first / 86400))
schedule="$((first / 60 % 60)) $((first / 3600 % 24)) * * *"
toolforge jobs run hrbot-cycle --image python3.11 --mount all --filelog \
    --schedule "$schedule" --timeout 14400 --emails onfailure \
    --command "HRbotWikiComment/.venv/bin/python -u HRbotWikiComment/toolforge_cycle.py --anchor $anchor --first-slot $first --publish-and-move"
toolforge jobs show hrbot-cycle
printf "%s\n" "$first" > output/publication/first-slot
if grep -Eq '(^|[[:space:]+|])hrbot-task4([[:space:]|]|$)' <<<"$jobs"; then
    toolforge jobs delete hrbot-task4
fi
echo "First UTC slot: $(date -u -d "@$first")"
echo "Next UTC slot: $(date -u -d "@$((first+172800))")"
toolforge jobs list
