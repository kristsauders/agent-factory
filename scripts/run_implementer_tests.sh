#!/bin/sh
# Nov 23: coder vs ornith35 as main implementer. Interleaved so neither model gets the quiet hours.
F=$HOME/factory; P=/usr/bin/python3
for run in "tasksched coder" "tasksched ornith35" "logstats ornith35" "logstats coder" "ledger coder" "ledger ornith35" \
           "tasksched ornith35" "tasksched coder" "logstats coder" "logstats ornith35"; do
  set -- $run
  echo "$(date '+%F %T') $ agentic_eval --task $1 $2"
  $P -I $F/scripts/agentic_eval.py --task "$1" --timeout 3600 "$2" 2>&1 | sed 's/^/  /'
done
echo "$(date '+%F %T') all done"
