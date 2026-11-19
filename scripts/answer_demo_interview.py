#!/usr/bin/env python3
"""Test helper: answers the DEMO-1 interview batches with fixed answers (stand-in for a human), then exits when the
interview is complete or the ticket leaves WAITING_INTERVIEW_ANSWERS."""
import json, subprocess, sys, time

T = "1%3ADEMO-1"
ANSWERS = {
    "Q04": "Sorted by SKU, so the output is deterministic.",
    "Q05": "1-based physical line number in the file: the header is line 1, the first data row is line 2.",
    "Q06": "Yes. The header must be exactly sku,name,quantity,unit_price_cents; otherwise raise ValueError mentioning line 1.",
    "Q07": "Reject rows with fewer or more than four fields. Empty sku, name, quantity or unit_price_cents counts as a missing field. Report the line number.",
    "Q08": "Value must parse with int() after stripping whitespace and be >= 0. Reject floats, scientific notation, text and negatives. Leading plus and leading zeros are fine.",
    "Q09": "ValueError for everything including duplicates, fail fast on the first invalid row, message includes 'line N'.",
    "Q10": "Skip blank or whitespace-only lines anywhere, including a trailing blank line.",
    "Q11": "Header-only file gives an empty Store. A zero-byte file is an error (missing header) reported as line 1.",
    "Q12": "No extra constraints beyond non-empty. Duplicate check is exact and case-sensitive.",
    "Q13": "Option (a)/(b) without touching store.py: tests compare sorted lists of items (Item dataclasses compare by value). Do not add __eq__ to Store.",
    "Q14": "Import directly from inventory.csv_io, matching the existing style. No re-export.",
    "Q15": "Yes, tests/test_csv_io.py with those cases, plus a test for a malformed header and for blank-line skipping.",
}


def api(method, path, body=None):
    cmd = ["sh", "-c", 'exec "$HOME/factory/scripts/lt_api.sh" "$@"', "lt", method, path] + ([json.dumps(body)] if body else [])
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    return json.loads(out) if out.strip() else {}


done_batches = set()
while True:
    t = api("GET", f"/api/tickets/{T}")
    if t.get("status") != "WAITING_INTERVIEW_ANSWERS":
        print("ticket status", t.get("status"), (t.get("errorMessage") or "")[:200]); break
    s = api("GET", f"/api/tickets/{T}/interview").get("session") or {}
    cb = s.get("currentBatch") or {}
    n = cb.get("batchNumber")
    if not cb.get("questions") or n in done_batches:
        time.sleep(15); continue
    answers, selected = {}, {}
    for q in cb["questions"]:
        if q.get("answerType") in ("single_choice", "multi_choice") and q.get("options"):
            ids = [o["id"] for o in q["options"]]
            selected[q["id"]] = ["yes"] if "yes" in ids else ids[:1]
        else:
            answers[q["id"]] = ANSWERS.get(q["id"], "Use your best judgement, consistent with the ticket and earlier answers.")
    r = api("POST", f"/api/tickets/{T}/answer-batch", {"batchNumber": n, "answers": answers, "selectedOptions": selected})
    print(time.strftime("%H:%M:%S"), "batch", n, [q["id"] for q in cb["questions"]], "->", json.dumps(r)[:150], flush=True)
    done_batches.add(n)
    if cb.get("isComplete") or r.get("isComplete"):
        print("interview complete"); break
    time.sleep(10)
