#!/bin/sh
# Starts the OpenCode server (web UI on :4096, password protected), waits for it, then runs LoopTroop in the foreground.
set -eu
# LoopTroop refuses to start if its daemon records point at a process that is gone (e.g. after a crash, a reboot, or
# a previous host-side run). Inside the container no such process can exist, so move stale records aside.
D="${LOOPTROOP_CONFIG_DIR:-$HOME/.looptroop}"
if [ -f "$D/daemon.json" ]; then
  python3 -I -c '
import json, os, sys, time
d = sys.argv[1]; pid = json.load(open(os.path.join(d, "daemon.json"))).get("pid")
if not pid or not os.path.exists(f"/proc/{pid}") or open(f"/proc/{pid}/comm").read().strip() not in ("node", "looptroop"):
    dst = os.path.join(d, "stale-daemon-records", time.strftime("%Y%m%d-%H%M%S")); os.makedirs(dst, exist_ok=True)
    for f in ("daemon.json", "daemon.lock"):
        if os.path.exists(os.path.join(d, f)): os.rename(os.path.join(d, f), os.path.join(dst, f))
    print("moved stale LoopTroop daemon records to", dst)
' "$D" || true
fi
opencode serve --hostname 0.0.0.0 --port 4096 &
OC=$!
for i in $(seq 1 60); do
  curl -s -o /dev/null http://127.0.0.1:4096/ && break
  sleep 1
done
looptroop start --foreground --port 3000 &
LT=$!
trap 'looptroop stop >/dev/null 2>&1 || true; kill $OC 2>/dev/null || true; wait' TERM INT
# exit (and let systemd restart us) if either process dies
while kill -0 $OC 2>/dev/null && kill -0 $LT 2>/dev/null; do sleep 5; done
kill $OC $LT 2>/dev/null || true
exit 1
