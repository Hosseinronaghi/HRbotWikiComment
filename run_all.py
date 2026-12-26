"""Run all three previews with a single frozen contribution list."""
import argparse
from pathlib import Path
import json
import subprocess
import sys
from batch import process
from storage import DATABASE, history
from task6 import contributions
from audit import save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=12, choices=range(1,21))
    args = parser.parse_args()
    from publish import snapshot, encoded, write
    out = Path("output/task6")
    seal = out.parent/"complete.json"
    seal.unlink(missing_ok=True)

    def run(*cmd):
        subprocess.run([sys.executable, str(Path(__file__).resolve().with_name(cmd[0])), *cmd[1:]], check=True)

    run("archive_plan.py")
    edits = history(contributions, 0)
    run("task6.py", "--limit", "0", "--resolve-budget", "0", "--local-history")
    audit = json.loads((out/"excluded-audit.json").read_text(encoding="utf-8"))
    skipped = {r["revid"] for r in audit}
    flagged = {r["revid"] for r in audit if r["flags"]}
    flagged.update(r["source_revision"] for r in audit if r.get("source_revision"))
    queue = [e for e in edits if e["revid"] in flagged]
    queue.extend(e for e in edits if e["revid"] not in skipped)
    failed = process(queue, DATABASE, args.batch_size)
    save(out, "failed.json", failed)
    run("task6.py", "--limit", "0", "--resolve-budget", "0", "--local-history")
    print("نسخه‌های دریافت‌نشده", len(failed))
    if failed:
        sys.exit(1)
    write(seal, encoded(snapshot(out.parent)))


if __name__ == "__main__":
    main()
