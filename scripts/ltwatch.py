#!/usr/bin/env python3
"""usage: ltwatch.py TICKET -- logs status changes; exits when the ticket needs a decision, fails, or the API breaks."""
import json, subprocess, sys, time, os
T = sys.argv[1]; LOG = os.path.expanduser("~/factory/logs/n64p-lt.log"); API = os.path.expanduser("~/factory/scripts/lt_api.sh")
def get(path):
    out = subprocess.run([API, "GET", path], capture_output=True, text=True, timeout=60).stdout
    return json.loads(out)
def log(msg):
    line = time.strftime("%F %T ") + msg
    print(line, flush=True)
    with open(LOG, "a") as f: f.write(line + "\n")
import sqlite3
ODB = os.path.expanduser("~/factory/state/xdg-data/opencode/opencode.db"); STALL_MIN = 45
def activity():
    c = sqlite3.connect(f"file:{ODB}?mode=ro", uri=True, timeout=10)
    try: return max(c.execute("select coalesce(max(time_updated),0) from message").fetchone()[0], c.execute("select coalesce(max(time_updated),0) from part").fetchone()[0]) / 1000
    finally: c.close()
def beads():
    items = get(f"/api/tickets/{T}/beads/raw").get("items", [])
    done = sum(b.get("status") == "done" for b in items); cur = [b for b in items if b.get("status") == "in_progress"]
    fails = sum(len(b.get("failedIterationNotes") or []) for b in items)
    return f"{done}/{len(items)} done, now {','.join(f'{b['id']}#{b.get('iteration')}' for b in cur) or '-'}", fails
last, errs, lastb, start, lastf = None, 0, None, time.time(), None
while True:
    try:
        t = get(f"/api/tickets/{T}"); st = t["status"]
        q = get(f"/api/tickets/{T}/opencode/questions"); nq = len(q if isinstance(q, list) else q.get("questions", []))
        errs = 0
    except Exception as e:
        errs += 1; log(f"{T} api error {errs}: {e!r}"[:300])
        if errs >= 4: print("STOP api-error", flush=True); sys.exit(1)
        time.sleep(30); continue
    if st != last: log(f"{T} {st}"); last = st
    if st.startswith("WAITING_") or st in ("BLOCKED_ERROR", "COMPLETED", "CANCELED"):
        print(f"STOP {st}", flush=True); sys.exit(0)
    if nq: print(f"STOP question ({nq} pending) in {st}", flush=True); sys.exit(0)
    try:
        b, fails = beads()
        if b != lastb: log(f"{T} beads {b}"); lastb = b
        if lastf is not None and fails > lastf:
            log(f"{T} FAILED ITERATION ({fails} failure notes total) {b}"); print(f"STOP failed iteration: {b}", flush=True); sys.exit(0)
        lastf = fails
        idle = time.time() - max(activity(), start)
        if st == "CODING" and idle > STALL_MIN * 60:
            log(f"{T} STALL no OpenCode output for {idle/60:.0f} min"); print(f"STOP stall {idle/60:.0f} min", flush=True); sys.exit(0)
    except Exception as e:
        log(f"{T} progress check error: {e!r}"[:300])
    time.sleep(30)
