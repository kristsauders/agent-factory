#!/bin/sh
# Harder capability tests (Nov 27). Run when the machine is free for many hours (it uses the GPUs the whole time):
#     nohup ~/factory/scripts/run_hard_evals.sh > ~/factory/logs/hard-evals-$(date +%Y%m%d-%H%M).log 2>&1 &
# Optional: pass model names to test only those, e.g.  run_hard_evals.sh ornith35 strata-flashnext
# Optional: REPAIR=0 skips the repair test (e.g. to re-run only the agentic tasks)
#
#   1. restarts factory-agents so OpenCode loads the Strata models (it reads its config only at start)
#   2. verify_evals.py: the hidden tests must pass on each reference solution
#   3. repair_eval.py   (one request per model: fix 9 planted bugs, don't break correct code; ~minutes each)
#   4. agentic_eval.py  sheet    (spreadsheet engine, 102 hidden tests) and depsolve (semver + resolver, 136 hidden tests)
# Results: bench/repair-eval.jsonl, bench/agentic-eval.jsonl. Finished work goes to ~/factory/eval-archive/ (outside
# the agents container, so later models can't read earlier models' answers).
F=$HOME/factory; P=/usr/bin/python3
MODELS=${*:-"ornith35 coder bolt gptoss ornith122 strata-inkling strata-flashnext strata-hy4"}
say() { echo "$(date '+%F %T') $*"; }

say "restarting factory-agents"
docker restart factory-agents >/dev/null && for i in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' factory-agents 2>/dev/null)" = healthy ] && break; sleep 5; done
say "factory-agents: $(docker inspect -f '{{.State.Health.Status}}' factory-agents)"

# older eval work dirs are readable by the agents: archive them first
mkdir -p $F/eval-archive && find $F/repos/eval -mindepth 1 -maxdepth 1 -exec mv -t $F/eval-archive/ {} + 2>/dev/null

say "verify_evals"; $F/venv/bin/python $F/scripts/verify_evals.py || { say "hidden tests are broken; stopping"; exit 1; }

[ "${REPAIR:-1}" = 0 ] && say "skipping repair_eval" || for m in $MODELS; do
  say "repair_eval $m"; $P -I $F/scripts/repair_eval.py --timeout 3600 "$m" 2>&1 | sed 's/^/  /'
done
for task in sheet depsolve; do
  for m in $MODELS; do
    say "agentic_eval --task $task $m"
    $P -I $F/scripts/agentic_eval.py --task "$task" --timeout 7200 --archive "$m" 2>&1 | sed 's/^/  /'
  done
done
say "all done"
