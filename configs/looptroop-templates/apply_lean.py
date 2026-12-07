#!/usr/bin/env python3
"""Lean spec-driven LoopTroop: append operator instructions to the stock prompts and save them via the API.

Run after a LoopTroop upgrade (prompts are re-read from the stock defaults in ./original first, so it is idempotent).
Usage: apply_lean.py [--dry-run]
"""
import json, os, subprocess, sys, yaml
HERE = os.path.dirname(os.path.abspath(__file__))
API = os.path.expanduser("~/factory/scripts/lt_api.sh")
TAG = "[lean] "

SIZE = TAG + ("Size Budget (overrides any 'detailed'/'comprehensive' wording above): aim for 10,000-15,000 characters; 20,000 characters "
    "is a hard ceiling for the whole PRD (operator gates refuse larger ones). Before you answer, estimate the length; if it is over, "
    "cut repetition, background and implementation detail (the beads carry the how), never the decisions. "
    "Use 2-6 epics and few user stories; at most 5 one-line acceptance criteria and at most 4 short implementation steps per story. "
    "State each rule once (do not repeat it across sections); do not restate the interview. Add nothing the ticket and answers do not need: "
    "no tests of the tests (mutation gates), no git-diff checks, no extra tooling or targets that were not asked for.")
DECIDE = TAG + ("Decisions Rule: where the answers are silent, skipped or AI-resolved, make the call yourself and record it in the most "
    "relevant section as an item starting with 'Decision:' that states the choice and a one-line reason. Do not leave such choices implicit.")
PRIOR = TAG + ("Prior Specs: if docs/specs/ exists in the repository, read the earlier tickets' specs first and stay consistent with "
    "their decisions; if you must depart from one, record it as a 'Decision:' item that names the earlier ticket.")
INTERVIEW = TAG + ("Question Budget (overrides the guidance above): the default is NO questions. Ask a real question (at most 3) only "
    "for a decision that blocks the work, that a reasonable engineer could not settle from the ticket, the repository, AGENTS.md, "
    "docs/PLAN.md and docs/specs/, and where a wrong guess would waste the ticket. Everything else is decided later in the PRD and "
    "recorded as a 'Decision:' item. If nothing blocks (the usual case), output exactly one question with id Q01 and the text "
    "'NO-BLOCKERS: proceed with the ticket as written, deciding open points in the PRD?' (phase as the format requires); the "
    "operator skips it automatically.")
COVER_INTERVIEW = TAG + ("Report a gap only if it blocks the work as defined in the question budget above; missing detail is decided "
    "in the PRD, not asked. A NO-BLOCKERS interview is complete.")
TESTS = TAG + ("Test Quality Rule: tests check behaviour through the code's real interfaces (function outputs, program output, files a "
    "tool writes, emulator screenshots). Do not write tests that read source code or documentation as text to look for "
    "strings, calls, comments, constants or wording (no grepping .c/.py/.md files in tests); if a property cannot be observed, record "
    "it as a 'Decision:' or a review note instead. Prefer extending an existing test file or harness over adding a per-ticket copy; "
    "delete or replace a test that the change makes obsolete rather than adding a parallel one. 'A test that fails before the fix' "
    "means a behavioural test.")
DOCS = TAG + ("Docs Rule: keep README.md short (about 250 lines: what it is, how to build, run and test); detailed notes go in "
    "docs/. Do not quote volatile numbers (test counts, timings) in README.md.")
GATES = TAG + ("Required Gates: if AGENTS.md names gates that changes to certain paths must pass (for example an emulator smoke test), "
    "every bead that touches those paths runs them, and the last bead runs all of them. A gate that cannot run because of the "
    "environment is reported as such, never skipped silently or weakened.")
FIXED_BEADS = TAG + ("Mandatory Beads (operator policy, always include, in addition to the PRD-derived beads): "
    "(1) `record-spec`, no dependencies: copy the approved PRD at .ticket/prd.yaml verbatim to docs/specs/<TICKET-ID>-prd.yaml and the "
    "interview at .ticket/interview.yaml to docs/specs/<TICKET-ID>-interview.yaml, and add one line for the ticket (id, title, one-sentence "
    "summary) to docs/specs/README.md (create it with a one-line header if missing); append a section '## <TICKET-ID>: <title>' to "
    "docs/DECISIONS.md (create it with a one-line header if missing) listing every 'Decision:' item of the PRD as one bullet each, "
    "verbatim, so the decision history stays readable without the YAML; if tests/test_spec_records.py exists, also "
    "register the ticket there in every table it keeps (e.g. RECORDED_TICKETS, EXPECTED_SUMMARY, EXPECTED_TITLE, RECORDED_SHA256) "
    "so the whole test file passes; test: the files exist, the PRD copy is byte-identical to .ticket/prd.yaml, and "
    "`python3 -m pytest -q tests/test_spec_records.py` passes when that file exists. "
    "(2) `final-review`, blocked by every bead except `review-fixes`: call the `reviewer-hy4` subagent exactly once (never a second "
    "time, never in parallel). Scope: run `git fetch -q origin && git merge-base origin/main HEAD` and review only `git diff "
    "<merge-base>..HEAD`, excluding generated or vendored files (test vectors, generated headers, lockfiles, data dumps, docs/specs/) "
    "with `-- . ':(exclude)<path>'`; if `--shortstat` still shows over ~3,000 lines, limit the call to product code (e.g. src/, rom/, "
    "tools/) and list what was left out. Brief: the ticket goal, the PRD path, the diff command, the project's test command, and "
    "'Read diff hunks plus the context you need. Report functional defects only (wrong behaviour, deviations from the PRD, wrong signs, "
    "axes, units or constants, mishandled inputs, tests that cannot fail, tests that grep source or docs instead of checking behaviour, "
    "unchecked error paths), each with severity, file:line, why, "
    "minimal fix; end with APPROVE or REQUEST_CHANGES and counts by severity; under 1000 words.' Record `date -u +%FT%TZ` before and "
    "after the call. Write docs/reviews/<TICKET-ID>-final-review.md with the timestamps, elapsed minutes, the scope, and the reviewer's "
    "reply verbatim, then commit it; change no code in this bead. Test: the file exists and contains APPROVE or REQUEST_CHANGES. "
    "(3) `review-fixes`, the last bead, blocked by `final-review`: read docs/reviews/<TICKET-ID>-final-review.md (it is the only copy "
    "of the review; do not call any reviewer), verify each high and medium finding against the code and the PRD, fix the real ones "
    "with a test that fails before the fix, do not change correct code to satisfy a wrong finding, and append a verdict per finding "
    "(confirmed and fixed / rejected and why / open) to that file; tests: the project's full test command (plus its build/cross "
    "target if the ticket has one). "
    "Keep all three beads through refinement, coverage revision and expansion; they need no PRD story mapping.")
COVER_BEADS = TAG + ("The `record-spec`, `final-review` and `review-fixes` beads are mandated by operator policy: never report "
    "them as gaps or unmapped work, and never remove them.")
BEAD_REVIEW = TAG + ("Per-Bead Review (operator policy; this is an explicit review request): before you change anything, run "
    "`git rev-parse HEAD` and keep it as BASE. When the bead's checks pass, commit your work, then call the `reviewer` subagent once "
    "(skip this only for `record-spec`, `final-review` and beads that changed nothing but docs). Give it: the bead id and title, the bead's "
    "description, acceptance criteria and test commands copied from `bead_data`, the ticket's PRD path (.ticket/prd.yaml), and "
    "'Review ONLY this bead's change: `git diff BASE..HEAD`; read surrounding code as needed. Look for real defects: wrong behaviour, "
    "deviations from the PRD or the bead's spec, wrong signs, axes, units or constants, inputs that are silently mishandled, tests "
    "that cannot fail or miss the behaviour they claim to cover, tests that grep source or docs as text, and unchecked error paths. Do not report style. For each finding: "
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
    "PROM5":   [COVER_INTERVIEW],
    "PROM10b": [SIZE, DECIDE, PRIOR, TESTS, DOCS],
    "PROM12":  [SIZE, DECIDE, TESTS],
    "PROM13":  [COVER_PRD],
    "PROM13b": [SIZE, DECIDE, TESTS],
    "PROM20":  [FIXED_BEADS, PRIOR, TESTS, GATES],
    "PROM22":  [FIXED_BEADS, TESTS, GATES],
    "PROM23":  [COVER_BEADS],
    "PROM24":  [COVER_BEADS],
    "PROM25":  [COVER_BEADS],
    "PROM_CODING": [BEAD_REVIEW, TESTS, DOCS, GATES],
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
