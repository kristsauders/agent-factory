#!/usr/bin/env python3
"""ExecStartPre for looptroop.service: if LoopTroop's daemon records point at a process that no longer exists
(after a reboot or a forced kill), move them aside so the daemon can start. Live processes are never touched."""
import json, os, time
d = os.path.expanduser("~/factory/state/looptroop")
rec = os.path.join(d, "daemon.json")
try:
    pid = json.load(open(rec)).get("pid")
except Exception:
    raise SystemExit(0)
if pid and os.path.exists(f"/proc/{pid}"):
    raise SystemExit(0)   # still alive: leave it to LoopTroop
dst = os.path.join(d, "stale-daemon-records", time.strftime("%Y%m%d-%H%M%S"))
os.makedirs(dst, exist_ok=True)
for f in ("daemon.json", "daemon.lock"):
    if os.path.exists(os.path.join(d, f)):
        os.rename(os.path.join(d, f), os.path.join(dst, f))
print(f"moved stale LoopTroop daemon records (pid {pid} is gone) to {dst}")
