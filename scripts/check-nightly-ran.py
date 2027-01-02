#!/usr/bin/env python3
"""Turn red when the nightly did not run, or ended without a verdict (crucible#202).

Neither case reports itself. A schedule that GitHub drops leaves no run at all, and a cancelled
run (time limit, runner eviction) kills the nightly's own reporting step and reads as
`cancelled`, not as red. `.github/workflows/nightly-watch.yml` runs this.

  python3 scripts/check-nightly-ran.py              # the real runs on main (needs `gh` + a token)
  python3 scripts/check-nightly-ran.py --selftest   # the rule alone, offline
"""
import datetime
import json
import subprocess
import sys

REPO = "sofa-buffers/crucible"
# GitHub starts the nightly up to 19 h after its cron time. In the 169 runs listed up to
# 2027-01-01 a merely late one came at most 33.6 h after its predecessor; the skipped
# 2026-09-20 left 47 h.
MAX_AGE_H = 36


def verdict(runs, now):
    """The problems with `runs` (newest first: createdAt, status, conclusion, url)."""
    if not runs:
        return ["nightly.yml has no run on main at all"]
    problems = []
    newest = runs[0]
    created = datetime.datetime.fromisoformat(newest["createdAt"].replace("Z", "+00:00"))
    age = (now - created).total_seconds() / 3600
    if age > MAX_AGE_H:
        problems.append(f"the newest nightly is {age:.0f} h old (limit {MAX_AGE_H} h), so a night "
                        f"was skipped: {newest['url']}")
    done = next((r for r in runs if r["status"] == "completed"), None)
    # `failure` is red already, and names its own cause
    if done and done["conclusion"] not in ("success", "failure"):
        problems.append(f"the last finished nightly ended as `{done['conclusion']}` and gave no "
                        f"verdict: {done['url']}")
    return problems


def selftest():
    now = datetime.datetime(2026, 9, 21, 12, 0, tzinfo=datetime.timezone.utc)

    def run(hours_ago, conclusion="success"):
        at = (now - datetime.timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {"createdAt": at, "status": "completed" if conclusion else "in_progress",
                "conclusion": conclusion or "", "url": "-"}

    cases = [
        ("a fresh green run", [run(2), run(26)], 0),
        ("a late one, still inside the limit", [run(34)], 0),
        ("a skipped night", [run(37), run(61)], 1),
        ("no run at all", [], 1),
        ("a cancelled run", [run(3, "cancelled"), run(27)], 1),
        ("a cancelled run, and the next one has not finished", [run(1, None), run(25, "cancelled")], 1),
        ("a cancelled run, and a finished one since", [run(1), run(25, "cancelled")], 0),
        ("a red run speaks for itself", [run(3, "failure")], 0),
        ("cancelled, then a skipped night", [run(40, "cancelled")], 2),
    ]
    failed = 0
    for name, runs, want in cases:
        got = len(verdict(runs, now))
        failed += got != want
        print(f"{'ok  ' if got == want else 'FAIL'} {name}: {got} problem(s)")
    return 1 if failed else 0


def main(argv):
    if argv[1:] == ["--selftest"]:
        return selftest()
    if argv[1:]:
        print(__doc__, file=sys.stderr)
        return 2
    # A failing `gh` raises: a watch that cannot look must not report green.
    out = subprocess.run(["gh", "run", "list", "--repo", REPO, "--workflow", "nightly.yml",
                          "--branch", "main", "--limit", "10", "--json",
                          "createdAt,status,conclusion,url"],
                         check=True, stdout=subprocess.PIPE, text=True).stdout
    runs = sorted(json.loads(out), key=lambda r: r["createdAt"], reverse=True)
    problems = verdict(runs, datetime.datetime.now(datetime.timezone.utc))
    for p in problems:
        print(f"::error title=nightly::{p}")
    if not problems:
        print(f"OK: the newest nightly started {runs[0]['createdAt']}: {runs[0]['url']}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
