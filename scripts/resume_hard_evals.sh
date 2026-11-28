#!/bin/sh
# Resume the Nov 27-28 hard-eval run where it was paused (Nov 28 08:46, reboot to enable XMP). See bench/HARD-EVALS-STATUS.md.
#     nohup ~/factory/scripts/resume_hard_evals.sh > ~/factory/logs/hard-evals-$(date +%Y%m%d-%H%M).log 2>&1 &
# Runs only what is still missing: depsolve for 5 models, then the two sheet re-runs (their first runs were disturbed
# by a leftover session). Each session has up to 2 hours; expect roughly 6-12 hours in total.
F=$HOME/factory; P=/usr/bin/python3
say() { echo "$(date '+%F %T') $*"; }

say "restarting factory-agents"
docker restart factory-agents >/dev/null && for i in $(seq 60); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' factory-agents 2>/dev/null)" = healthy ] && break; sleep 5; done
say "factory-agents: $(docker inspect -f '{{.State.Health.Status}}' factory-agents)"
mkdir -p $F/eval-archive && find $F/repos/eval -mindepth 1 -maxdepth 1 -exec mv -t $F/eval-archive/ {} + 2>/dev/null
say "verify_evals"; $F/venv/bin/python $F/scripts/verify_evals.py || { say "hidden tests are broken; stopping"; exit 1; }

for m in gptoss ornith122 strata-inkling strata-flashnext strata-hy4; do
  say "agentic_eval --task depsolve $m"
  $P -I $F/scripts/agentic_eval.py --task depsolve --timeout 7200 --archive "$m" 2>&1 | sed 's/^/  /'
done
for m in ornith122 strata-inkling; do
  say "agentic_eval --task sheet $m (re-run)"
  $P -I $F/scripts/agentic_eval.py --task sheet --timeout 7200 --archive "$m" 2>&1 | sed 's/^/  /'
done
say "all done"
