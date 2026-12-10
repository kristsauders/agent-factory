#!/bin/sh
# Temporary watcher: confirm N64P-19 bead-12 self-heals after the hung-tool-call
# iteration timeout (~04:45:30Z). Logs status/bead/latest-session every 30s.
# Usage: n64p19_recovery_watch.sh [max_minutes] [ticket_urlencoded]
MAX_MIN=${1:-25}
LOG=~/factory/logs/n64p19_recovery_watch.log
API=~/factory/scripts/lt_api.sh
TID="${2:-2%3AN64P-19}"
i=0
while [ $i -lt $((MAX_MIN * 2)) ]; do
  i=$((i + 1))
  LINE=$($API GET "/api/tickets/$TID" 2>/dev/null | python3 -c "
import json,sys
try:
    t=json.load(sys.stdin)
except Exception:
    print('parse-error'); raise SystemExit
print('status=%s bead=%s prev=%s' % (t.get('status'), t.get('currentBead'), t.get('previousStatus')))
" 2>/dev/null)
  SESS=$(cd ~/factory/repos/n64-planetarium 2>/dev/null && python3 -c "
import sqlite3
try:
    db=sqlite3.connect('file:.looptroop/db.sqlite?mode=ro',uri=True)
    tid=db.execute(\"SELECT id FROM tickets WHERE external_id='N64P-19'\").fetchone()[0]
    r=db.execute('SELECT session_id,bead_id,state,created_at FROM opencode_sessions WHERE ticket_id=? ORDER BY created_at DESC LIMIT 1',(tid,)).fetchone()
    print('sess=%s bead=%s state=%s created=%s' % r if r else 'sess=none')
except Exception as e:
    print('sess-err')
" 2>/dev/null)
  echo "$(date -u +%FT%TZ) $LINE | $SESS" >> "$LOG"
  # stop early if the ticket left CODING into a gate/terminal or a brand-new session appeared
  case "$LINE" in
    *WAITING_*|*BLOCKED*|*COMPLETED*|*CANCELED*) echo "$(date -u +%FT%TZ) reached $LINE - watcher done" >> "$LOG"; exit 0;;
  esac
  sleep 30
done
echo "$(date -u +%FT%TZ) max minutes reached, watcher exiting" >> "$LOG"