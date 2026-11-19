#!/bin/sh
# Call the local LoopTroop API: lt_api.sh METHOD PATH [JSON]
T=$(python3 -I -c 'import json,os;print(json.load(open(os.path.expanduser("~/factory/state/looptroop/daemon.json")))["apiToken"])')
if [ -n "$3" ]; then
  curl -s -X "$1" -H "Authorization: Bearer $T" -H 'Content-Type: application/json' --data "$3" "http://127.0.0.1:3000$2"
else
  curl -s -X "$1" -H "Authorization: Bearer $T" "http://127.0.0.1:3000$2"
fi
