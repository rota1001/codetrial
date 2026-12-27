"""Time ready-label.py's query against sysprog21/codetrial at two page sizes.

One try per read, no retry, alternating which size goes first. Reads only.
Waits for the rate limit to reset rather than letting it look like a failure.
"""
import importlib.util
import json
import subprocess
import sys
import time

ROUNDS = 10
sys.path.insert(0, "upstream/scripts")
spec = importlib.util.spec_from_file_location("ready", "upstream/scripts/ready-label.py")
ready = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ready)
QUERY = ready.QUERY + ready.THREAD
OLD = "pullRequests(states: OPEN, first: 50, after"
assert QUERY.count(OLD) == 1


def say(**row):
    print(json.dumps(row), flush=True)


def budget():
    out = subprocess.run(
        ["gh", "api", "rate_limit", "--jq", ".resources.graphql"],
        capture_output=True, text=True, check=True,
    ).stdout
    return json.loads(out)


def read(size):
    query = QUERY.replace(OLD, OLD.replace("50", str(size)))
    seconds, cursor, prs = [], None, 0
    while True:
        args = ["gh", "api", "graphql", "-f", "owner=sysprog21", "-f", "name=codetrial", "-f", f"query={query}"]
        if cursor:
            args += ["-f", f"endCursor={cursor}"]
        start = time.monotonic()
        got = subprocess.run(args, capture_output=True, text=True)
        seconds.append(round(time.monotonic() - start, 1))
        if got.returncode:
            return {"ok": False, "error": got.stderr.strip()[:200], "page_seconds": seconds}
        page = json.loads(got.stdout)["data"]["repository"]["pullRequests"]
        prs += len(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return {"ok": True, "pull_requests": prs, "page_seconds": seconds}
        cursor = page["pageInfo"]["endCursor"]


total = {50: [0, 0, 0], 10: [0, 0, 0]}
for n in range(1, ROUNDS + 1):
    left = budget()
    if left["remaining"] < 400:
        say(waiting_for_rate_limit=left)
        time.sleep(max(0, left["reset"] - time.time()) + 5)
    for size in (50, 10) if n % 2 else (10, 50):
        row = read(size)
        say(round=n, page_size=size, **row)
        t = total[size]
        t[0] += 1
        t[1] += not row["ok"]
        t[2] = max(t[2], *row["page_seconds"])
        time.sleep(3)
for size, (reads, failed, slowest) in total.items():
    say(page_size=size, reads=reads, failed=failed, slowest_page_seconds=slowest)