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
FIXED_BEADS = TAG + ("Mandatory Bead (operator policy, always include, in addition to the PRD-derived beads): "
    "`record-spec`, no dependencies: copy the approved PRD at .ticket/prd.yaml verbatim to docs/specs/<TICKET-ID>-prd.yaml and the "
    "interview at .ticket/interview.yaml to docs/specs/<TICKET-ID>-interview.yaml, and add one line for the ticket (id, title, one-sentence "
    "summary) to docs/specs/README.md (create it with a one-line header if missing); test: the files exist and the PRD copy is "
    "byte-identical to .ticket/prd.yaml. Keep it through refinement, coverage revision and expansion; it needs no PRD story mapping. "
    "Do not add a whole-ticket review bead: every bead is reviewed on its own as part of implementing it.")
COVER_BEADS = TAG + ("The `record-spec` bead is mandated by operator policy: never report it as a gap or unmapped work, and never "
    "remove it. A missing review bead is not a gap (reviews happen inside each bead).")
BEAD_REVIEW = TAG + ("Per-Bead Review (operator policy; this is an explicit review request): before you change anything, run "
    "`git rev-parse HEAD` and keep it as BASE. When the bead's checks pass, commit your work, then call the `reviewer` subagent once "
    "(skip this only for `record-spec` and for beads that changed nothing but docs). Give it: the bead id and title, the bead's "
    "description, acceptance criteria and test commands copied from `bead_data`, the ticket's PRD path (.ticket/prd.yaml), and "
    "'Review ONLY this bead's change: `git diff BASE..HEAD`; read surrounding code as needed. Look for real defects: wrong behaviour, "
    "deviations from the PRD or the bead's spec, wrong signs, axes, units or constants, inputs that are silently mishandled, tests "
    "that cannot fail or miss the behaviour they claim to cover, and unchecked error paths. Do not report style. For each finding: "
    "severity (high/medium/low), file:line, why, minimal fix. End with APPROVE or REQUEST_CHANGES and counts by severity; under "
    "1000 words.' Then verify each high and medium finding against the code and the PRD yourself: fix the real ones (and trivial "
    "real lows), add or correct a test that would have caught it, rerun the checks and commit; do not change correct code to satisfy "
    "a wrong finding. If you fixed anything, make at most one follow-up reviewer call scoped to `git diff` of your fix commits. "
    "Record in the bead's final commit message one line: `Review: <verdict>; fixed: <ids or none>; rejected: <ids and why, or none>`. "
    "Set the qualitative check to pass only after this.")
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
    "PROM_CODING": [BEAD_REVIEW],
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
