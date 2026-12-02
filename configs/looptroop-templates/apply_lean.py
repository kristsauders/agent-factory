#!/usr/bin/env python3
"""Lean spec-driven LoopTroop: append operator instructions to the stock prompts and save them via the API.

Run after a LoopTroop upgrade (prompts are re-read from the stock defaults in ./original first, so it is idempotent).
Usage: apply_lean.py [--dry-run]
"""
import json, os, subprocess, sys, yaml
HERE = os.path.dirname(os.path.abspath(__file__))
API = os.path.expanduser("~/factory/scripts/lt_api.sh")
TAG = "[lean] "

SIZE = TAG + ("Size Budget (overrides any 'detailed'/'comprehensive' wording above): keep the whole PRD under ~20,000 characters. "
    "Use 2-6 epics and few user stories; at most 5 one-line acceptance criteria and at most 4 short implementation steps per story. "
    "State each rule once (do not repeat it across sections); do not restate the interview. Add nothing the ticket and answers do not need: "
    "no tests of the tests (mutation gates), no git-diff checks, no extra tooling or targets that were not asked for.")
DECIDE = TAG + ("Decisions Rule: where the answers are silent, skipped or AI-resolved, make the call yourself and record it in the most "
    "relevant section as an item starting with 'Decision:' that states the choice and a one-line reason. Do not leave such choices implicit.")
PRIOR = TAG + ("Prior Specs: if docs/specs/ exists in the repository, read the earlier tickets' specs first and stay consistent with "
    "their decisions; if you must depart from one, record it as a 'Decision:' item that names the earlier ticket.")
INTERVIEW = TAG + ("Question Budget (overrides the guidance above): ask at most 3 questions, and only about decisions that block the "
    "work and that a reasonable engineer could not settle from the ticket, the repository and docs/specs/. Everything else is decided "
    "later in the PRD and recorded as a 'Decision:' item. If nothing blocks, ask a single question that confirms scope.")
FIXED_BEADS = TAG + ("Mandatory Beads (operator policy, always include, in addition to the PRD-derived beads): "
    "(1) `record-spec`, no dependencies: copy the approved PRD at .ticket/prd.yaml verbatim to docs/specs/<TICKET-ID>-prd.yaml and the "
    "interview at .ticket/interview.yaml to docs/specs/<TICKET-ID>-interview.yaml, and add one line for the ticket (id, title, one-sentence "
    "summary) to docs/specs/README.md (create it with a one-line header if missing); test: the files exist and the PRD copy is "
    "byte-identical to .ticket/prd.yaml. "
    "(2) `final-review`, the last bead, blocked by every other bead: a review is explicitly requested, so call the `reviewer` subagent "
    "once with the ticket goal and the project's test/lint/build commands. Scope the review to this ticket's own hand-written changes: "
    "first run `git fetch -q origin && git merge-base origin/main HEAD` and review only `git diff <that merge-base>..HEAD`, excluding "
    "generated or vendored files (test vectors, generated headers, lockfiles, data dumps) with `-- . ':(exclude)<path>'`; check the size "
    "with `--shortstat`, and if it is still over ~4,000 lines, split it by area (e.g. src/, tests/, build files) into separate reviewer "
    "calls. Tell the reviewer to read diff hunks plus minimal context, not whole files, to look for real functional defects rather than "
    "style, and to keep its verdict within its reply limit. Reviews are slow (a local reviewer reads roughly 2,000-4,000 diff lines "
    "an hour), so make the reviewer calls one at a time, never in parallel, and act on each one as soon as it returns: commit fixes "
    "for every high and medium finding (and trivial low ones) before starting the next area, so findings are never lost to the iteration "
    "time limit. After all areas, rerun those commands and, if anything was fixed, make one short follow-up reviewer call scoped only to "
    "the diff of your fix commits (at most 2 such rounds); record the verdict and what was fixed or left open; "
    "tests: the project's full test command (plus its build/cross target if the ticket has one). "
    "Keep both beads through refinement, coverage revision and expansion; they need no PRD story mapping.")
COVER_BEADS = TAG + ("The `record-spec` and `final-review` beads are mandated by operator policy: never report them as gaps or "
    "unmapped work, and never remove them.")
COVER_PRD = TAG + ("Report only real gaps (a requirement or decision from the answers that the PRD misses or contradicts). Do not ask "
    "for more detail, restatement or extra tests; the PRD is deliberately short.")

EDITS = {
    "PROM1":   [INTERVIEW],
    "PROM10b": [SIZE, DECIDE, PRIOR],
    "PROM12":  [SIZE, DECIDE],
    "PROM13":  [COVER_PRD],
    "PROM13b": [SIZE, DECIDE],
    "PROM20":  [FIXED_BEADS, PRIOR],
    "PROM22":  [FIXED_BEADS],
    "PROM23":  [COVER_BEADS],
    "PROM24":  [COVER_BEADS],
    "PROM25":  [COVER_BEADS],
}

def main(dry):
    for pid, extra in EDITS.items():
        t = yaml.safe_load(open(os.path.join(HERE, "original", f"{pid}.yaml")))
        t["instructions"] = [i for i in t["instructions"] if not str(i).startswith(TAG)] + extra
        src = yaml.safe_dump(t, sort_keys=False, width=1000, allow_unicode=True)
        os.makedirs(os.path.join(HERE, "lean"), exist_ok=True)
        open(os.path.join(HERE, "lean", f"{pid}.yaml"), "w").write(src)
        if dry:
            print(pid, "dry-run", len(src)); continue
        out = subprocess.run([API, "PUT", f"/api/prompts/{pid}", json.dumps({"source": src})], capture_output=True, text=True).stdout
        r = json.loads(out)
        print(pid, "ERRORS" if r.get("errors") else "ok", r.get("errors") or "", r.get("warnings") or "", "modified=%s" % r.get("modified"))

if __name__ == "__main__":
    main("--dry-run" in sys.argv)
