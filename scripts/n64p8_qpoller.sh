#!/bin/sh
# Answer AI questions for a ticket within their 5-min window while CODING/REFINING runs.
# Usage: n64p8_qpoller.sh [max_minutes] [ticket_id_urlencoded]  (defaults: 90, 2%3AN64P-8)
# Logs to ~/factory/logs/n64p8_qpoller.log.
# v2 (2026-12-06): answers EVERY pending question in-window. Known patterns get
# tailored answers; anything else gets a delegation-directive answer (user
# delegated all questions 2026-12-05). Full question text is logged so the
# 20-min watcher can audit and record decisions.
MAX_MIN=${1:-90}
LOG=~/factory/logs/n64p8_qpoller.log
API=~/factory/scripts/lt_api.sh
TID="${2:-2%3AN64P-8}"
i=0
while [ $i -lt $((MAX_MIN * 2)) ]; do
  i=$((i + 1))
  STATUS=$($API GET "/api/tickets/$TID" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('status',''))" 2>/dev/null)
  if [ -z "$STATUS" ]; then sleep 30; continue; fi
  case "$STATUS" in
    WAITING_*|BLOCKED_ERROR|COMPLETED|CANCELED|CANCELLED)
      echo "$(date '+%F %T') status=$STATUS - gate/terminal reached, watcher takes over" >> "$LOG"
      exit 0
      ;;
  esac
  # dump + classify pending questions; emit answer commands for each
  $API GET "/api/tickets/$TID/opencode/questions" 2>/dev/null | python3 -c "
import json,sys
DIRECTIVE = ('Auto-approved under the user delegation of 2026-12-05: proceed with the '
             'simplest, most defensible interpretation consistent with the bead text, the '
             'PRD, and the existing specs. If your preferred reading conflicts with the '
             'bead or PRD, choose the reading that does not, and state the assumption in '
             'a code comment or spec record. Do not wait for further input; keep going.')
d=json.load(sys.stdin)
for q in d.get('questions',[]):
    rid=q.get('requestId','')
    qs=q.get('questions',[])
    for sub in qs:
        text=' '.join(str(x.get('question','')) for x in qs)
        hdr=str(sub.get('header','')).lower()
        if ('edit' in text and 'tool' in text) or 'missing tools' in hdr or 'next action' in hdr:
            ans='You do not need edit or shell tools in this phase. Output the refined beads YAML document directly as your response text; nothing is applied to files and no tests run here.'
        else:
            ans=DIRECTIVE
        opts=[o.get('label','') for o in sub.get('options',[]) if o.get('label')]
        print('PENDING', rid, '|', str(sub.get('question',''))[:200])
        print('ANSWER', rid, json.dumps({"answers": [[opts[0] if opts else '', ans]]}))
" 2>/dev/null | while read -r KIND RID REST; do
    [ -z "$RID" ] && continue
    case "$KIND" in
      PENDING) echo "$(date '+%F %T') $REST" >> "$LOG" ;;
      ANSWER)
        R=$($API POST "/api/tickets/$TID/opencode/questions/$RID/reply" "$REST" 2>&1)
        echo "$(date '+%F %T') replied to $RID: $(echo "$R" | head -c 200)" >> "$LOG"
        case "$R" in
          *error*|*Error*)
            # fallback: label-only reply, then bare free-text
            R2=$($API POST "/api/tickets/$TID/opencode/questions/$RID/reply" '{"answers":[["Proceed","Auto-approved under user delegation; keep going."]]}' 2>&1)
            echo "$(date '+%F %T') fallback reply for $RID: $(echo "$R2" | head -c 200)" >> "$LOG"
            ;;
        esac
        ;;
    esac
  done
  sleep 30
done
echo "$(date '+%F %T') max minutes reached, poller exiting" >> "$LOG"