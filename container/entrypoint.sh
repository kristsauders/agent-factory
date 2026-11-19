#!/bin/sh
# Starts the OpenCode server (web UI on :4096, password protected), waits for it, then runs LoopTroop in the foreground.
set -eu
opencode serve --hostname 0.0.0.0 --port 4096 &
OC=$!
for i in $(seq 1 60); do
  curl -s -o /dev/null http://127.0.0.1:4096/ && break
  sleep 1
done
looptroop start --foreground --port 3000 &
LT=$!
# exit (and let Docker restart us) if either process dies
while kill -0 $OC 2>/dev/null && kill -0 $LT 2>/dev/null; do sleep 5; done
kill $OC $LT 2>/dev/null || true
exit 1
