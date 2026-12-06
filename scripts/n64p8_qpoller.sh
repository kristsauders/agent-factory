#!/bin/sh
# Answer known AI questions for N64P-8 within their 5-min window while REFINING_BEADS runs.
# Usage: n64p8_qpoller.sh [max_minutes]  (default 90)
# Logs to ~/factory/logs/n64p8_qpoller.log. Only answers the known "missing tools" question;
# anything else is logged and left alone (the 20-min watcher decides).
MAX_MIN=${1:-90}
LOG=~/factory/logs/n64p8_qpoller.log
API=~/factory/scripts/lt_api.sh
TID="2%3AN64P-8"
i=0
while [ $i -lt $((MAX_MIN * 2)) ]; do
  i=$((i + 1))
  STATUS=$($API GET "/api/tickets/$TID" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('status',''))" 2>/dev/null)
  if [ -z "$STATUS" ]; then sleep 30; continue; fi
  case "$STATUS" in
    REFINING_BEADS|DRAFTING_BEADS|COUNCIL_VOTING_BEADS|VERIFYING_BEADS_COVERAGE|COUNCIL_DELIBERATING|SCANNING_RELEVANT_FILES)
      ;;
    *)
      echo "$(date '+%F %T') status=$STATUS - leaving phase-tracking loop" >> "$LOG"
      exit 0
      ;;
  esac
  # pending opencode questions?
  $API GET "/api/tickets/$TID/opencode/questions" 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
qs=d.get('questions',[])
if qs:
    for q in qs:
        print('PENDING', q.get('requestId',''), '|', str(q.get('questions',[{}])[0].get('question',''))[:120])
" >> "$LOG" 2>/dev/null
  # reply to the known "missing tools" question, if any is pending
  $API GET "/api/tickets/$TID/opencode/questions" 2>/dev/null | python3 -c "
import json,sys
d=json.load(sys.stdin)
for q in d.get('questions',[]):
    text=' '.join(str(x.get('question','')) for x in q.get('questions',[])).lower()
    hdr=str(q.get('questions',[{}])[0].get('header','')).lower()
    if ('edit' in text and 'tool' in text) or 'missing tools' in hdr or 'next action' in hdr:
        print(q.get('requestId',''))
" 2>/dev/null | while read -r RID; do
    [ -z "$RID" ] && continue
    EXPL="You do not need edit or shell tools in this phase. Output the refined beads YAML document directly as your response text; nothing is applied to files and no tests run here."
    R=$($API POST "/api/tickets/$TID/opencode/questions/$RID/reply" "{\"answers\":[[\"Use patch text\",\"$EXPL\"]]}")
    echo "$(date '+%F %T') replied to $RID: $(echo "$R" | head -c 120)" >> "$LOG"
    case "$R" in
      *error*)
        # retry with label only
        R2=$($API POST "/api/tickets/$TID/opencode/questions/$RID/reply" '{"answers":[["Use patch text"]]}')
        echo "$(date '+%F %T') fallback reply for $RID: $(echo "$R2" | head -c 120)" >> "$LOG"
        ;;
    esac
  done
  sleep 30
done
echo "$(date '+%F %T') max minutes reached, poller exiting" >> "$LOG"