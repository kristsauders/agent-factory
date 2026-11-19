#!/usr/bin/env python3
"""Test helper: drives DEMO-1 through LoopTroop's human gates (stand-in for a person) and logs every status change.
Stops at BLOCKED_ERROR, at PRE_FLIGHT_CHECK failures, or when the ticket finishes."""
import json, subprocess, time

T = "1%3ADEMO-1"
APPROVE = {
    "WAITING_INTERVIEW_APPROVAL": "approve-interview",
    "WAITING_PRD_APPROVAL": "approve-prd",
    "WAITING_BEADS_APPROVAL": "approve-beads",
    "WAITING_EXECUTION_SETUP_APPROVAL": "approve-execution-setup-plan",
}


def api(method, path, body=None):
    cmd = ["sh", "-c", 'exec "$HOME/factory/scripts/lt_api.sh" "$@"', "lt", method, path] + ([json.dumps(body)] if body is not None else [])
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    try:
        return json.loads(out) if out.strip() else {}
    except ValueError:
        return {"raw": out[:300]}


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    open("/home/krists-auders/factory/logs/lt-demo.log", "a").write(line + "\n")


COUNCIL = {"COUNCIL_DELIBERATING", "COUNCIL_VOTING_INTERVIEW", "DRAFTING_PRD", "COUNCIL_VOTING_PRD",
           "DRAFTING_BEADS", "COUNCIL_VOTING_BEADS"}
last, tried, since, stopped = None, set(), time.time(), set()
while True:
    t = api("GET", f"/api/tickets/{T}")
    st = t.get("status")
    if st != last:
        log(f"{st} {(t.get('errorMessage') or '')[:250]}")
        last, since = st, time.time()
    # This ticket's council still includes the 32K-context planner, which overflows on these prompts: stop it after 6 min.
    if st in COUNCIL and st not in stopped and time.time() - since > 360:
        r = api("POST", f"/api/tickets/{T}/council/members/stop", {"phase": st, "memberId": "local/planner"})
        log(f"  stop planner in {st} -> {json.dumps(r)[:160]}")
        stopped.add(st)
    if st in APPROVE and st not in tried:
        tried.add(st)
        src = {"WAITING_INTERVIEW_APPROVAL": f"/api/tickets/{T}/interview",
               "WAITING_PRD_APPROVAL": f"/api/files/{T}/prd",
               "WAITING_BEADS_APPROVAL": f"/api/tickets/{T}/beads",
               "WAITING_EXECUTION_SETUP_APPROVAL": f"/api/tickets/{T}/execution-setup-plan"}.get(st)
        body = {}
        if st == "WAITING_BEADS_APPROVAL":
            import hashlib
            raw = api("GET", f"/api/tickets/{T}/beads/raw")
            if isinstance(raw, dict) and "content" in raw:
                body["expectedContentSha256"] = hashlib.sha256(raw["content"].encode()).hexdigest()
        elif src:
            sha = api("GET", src).get("contentSha256")
            if sha:
                body["expectedContentSha256"] = sha
        r = api("POST", f"/api/tickets/{T}/{APPROVE[st]}", body)
        log(f"  approve {APPROVE[st]} -> {json.dumps(r)[:250]}")
        if "error" in r:
            tried.discard(st)
    elif st == "WAITING_INTERVIEW_ANSWERS":
        subprocess.run(["python3", "-I", "/home/krists-auders/factory/scripts/answer_demo_interview.py"])
    elif st in ("BLOCKED_ERROR", "COMPLETED", "CANCELED") or (st and st.startswith("WAITING_") and st not in APPROVE):
        log(f"stopping driver at {st}")
        break
    time.sleep(20)
